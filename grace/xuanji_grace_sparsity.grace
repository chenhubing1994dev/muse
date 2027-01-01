// grace/xuanji_grace_sparsity.grace — 璇玑 · Grace 0.3.8 碎片密度与空匣巡检原生引擎 (28th Grace ELF · Module #103)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-sparsity <dir>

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

fn walk_collect(dir: str, mut files: StrVec, mut dirs: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                dirs.push(full)
                walk_collect(full, mut files, mut dirs)
            } else {
                files.push(full)
            }
        }
        i = i + 1
    }
}

fn is_dir_empty(dir: str) -> bool with fs.Read {
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            return false
        }
        i = i + 1
    }
    true
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    var dirs = StrVec.new()
    walk_collect(target_dir, mut files, mut dirs)

    let total_dirs = dirs.len()
    var empty_dirs: i64 = 0
    var di: i64 = 0
    while di < total_dirs {
        if is_dir_empty(dirs.get(di)) {
            empty_dirs = empty_dirs + 1
        }
        di = di + 1
    }

    let nf = files.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var tiny_files: i64 = 0
    var fi: i64 = 0
    while fi < nf {
        let sz = fs.file_size(files.get(fi))
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz < 4096 {
                tiny_files = tiny_files + 1
            }
        }
        fi = fi + 1
    }

    let tiny_pct = if total_files > 0 { (tiny_files * 100) / total_files } else { 0 }
    let avg_file_kb = if total_files > 0 { (total_bytes / 1024) / total_files } else { 0 }
    let dir_denom = total_dirs + 1
    let avg_files_per_dir = total_files / dir_denom

    var status = "紧凑规整"
    if empty_dirs > 0 {
        status = "含空匣待理"
    } else if tiny_pct >= 65 {
        status = "碎片偏多"
    } else if tiny_pct >= 35 {
        status = "轻度碎片"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalDirs\":$total_dirs,\"emptyDirs\":$empty_dirs,\"tinyFiles\":$tiny_files,\"tinyPct\":$tiny_pct,\"avgFileKb\":$avg_file_kb,\"avgFilesPerDir\":$avg_files_per_dir,\"status\":\"$status\",\"elapsedMs\":$elapsed}")
    0
}
