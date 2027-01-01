// grace/xuanji_grace_centennial.grace — 璇玑 · Grace 0.3.8 百器大成全栈总检原生引擎 (26th Grace ELF · Module #99 / 100模块盛典)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-centennial <dir>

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

fn ext_hash_bucket(p: str) -> i64 {
    let n = p.len()
    var dot: i64 = -1
    var i: i64 = n - 1
    while i >= 0 {
        let ch = p.byte_at(i)
        if ch == 46 {
            dot = i
            i = -1
        } else if ch == 47 {
            i = -1
        } else {
            i = i - 1
        }
    }
    if dot < 0 || dot + 1 >= n { return 0 }
    var h: i64 = 7
    var j: i64 = dot + 1
    while j < n {
        var c = p.byte_at(j)
        if c >= 65 && c <= 90 { c = c + 32 }
        h = (h * 31 + c) & 63
        j = j + 1
    }
    h
}

fn popcount64(mut x: i64) -> i64 {
    var c: i64 = 0
    var k: i64 = 0
    while k < 64 {
        if (x & 1) != 0 { c = c + 1 }
        x = x >> 1
        k = k + 1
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

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var largest_bytes: i64 = 0
    var empty_files: i64 = 0
    var ext_mask: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz > largest_bytes { largest_bytes = sz }
            if sz == 0 { empty_files = empty_files + 1 }
            let eb = ext_hash_bucket(p)
            ext_mask = ext_mask | (1 << eb)
        }
        i = i + 1
    }

    let sub_dirs = dirs.len()
    let unique_exts = popcount64(ext_mask)
    let total_kb = total_bytes / 1024
    let largest_kb = largest_bytes / 1024

    var score: i64 = 100
    if empty_files > 0 {
        score = score - empty_files * 4
    }
    if score < 20 { score = 20 }

    var grade = "甲等"
    if score < 70 {
        grade = "丙等"
    } else if score < 90 {
        grade = "乙等"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"subDirs\":$sub_dirs,\"totalBytes\":$total_bytes,\"totalKb\":$total_kb,\"largestKb\":$largest_kb,\"uniqueExts\":$unique_exts,\"emptyFiles\":$empty_files,\"healthScore\":$score,\"grade\":\"$grade\",\"milestone\":\"百器大成 · 100模块\",\"elapsedMs\":$elapsed}")
    0
}
