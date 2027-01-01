// grace/xuanji_grace_ledger_seal.grace — 璇玑 · Grace 0.3.8 百八总账封签与树指纹原生引擎 (30th Grace ELF · Module #107 / 108模块双满贯)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-ledger-seal <dir>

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

fn lower_byte(c: i64) -> i64 {
    if c >= 65 && c <= 90 { return c + 32 }
    c
}

fn ends_with_ci(s: str, suf: str) -> bool {
    let sn = s.len()
    let pn = suf.len()
    if sn < pn { return false }
    var i: i64 = 0
    while i < pn {
        if lower_byte(s.byte_at(sn - pn + i)) != lower_byte(suf.byte_at(i)) {
            return false
        }
        i = i + 1
    }
    true
}

fn hash_path_size(p: str, sz: i64) -> i64 {
    var h: i64 = 1469598103934665603
    let n = p.len()
    var i: i64 = 0
    while i < n {
        h = (h ^ p.byte_at(i)) * 1099511628211
        i = i + 1
    }
    h = (h ^ (sz & 255)) * 1099511628211
    h = (h ^ ((sz >> 8) & 255)) * 1099511628211
    h = (h ^ ((sz >> 16) & 255)) * 1099511628211
    h
}

fn hex_digit(v: i64) -> str {
    if v == 0 { return "0" }
    if v == 1 { return "1" }
    if v == 2 { return "2" }
    if v == 3 { return "3" }
    if v == 4 { return "4" }
    if v == 5 { return "5" }
    if v == 6 { return "6" }
    if v == 7 { return "7" }
    if v == 8 { return "8" }
    if v == 9 { return "9" }
    if v == 10 { return "a" }
    if v == 11 { return "b" }
    if v == 12 { return "c" }
    if v == 13 { return "d" }
    if v == 14 { return "e" }
    "f"
}

fn to_hex12(val: i64) -> str {
    var out = ""
    var shift: i64 = 44
    while shift >= 0 {
        let nib = (val >> shift) & 15
        let d = hex_digit(nib)
        out = "$out$d"
        shift = shift - 4
    }
    out
}

fn walk_tree(dir: str, mut files: StrVec, mut dirs: StrVec) with fs.Read {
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

    let nf = files.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var media_files: i64 = 0
    var code_files: i64 = 0
    var doc_files: i64 = 0
    var seal_xor: i64 = 0
    var seal_sum: i64 = 0

    var i: i64 = 0
    while i < nf {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            let fh = hash_path_size(p, sz)
            seal_xor = seal_xor ^ fh
            seal_sum = seal_sum + (fh & 65535)

            if ends_with_ci(p, ".png") || ends_with_ci(p, ".jpg") || ends_with_ci(p, ".jpeg") || ends_with_ci(p, ".webp") || ends_with_ci(p, ".wav") || ends_with_ci(p, ".mp4") || ends_with_ci(p, ".svg") {
                media_files = media_files + 1
            } else if ends_with_ci(p, ".wasm") || ends_with_ci(p, ".rs") || ends_with_ci(p, ".ts") || ends_with_ci(p, ".js") || ends_with_ci(p, ".svelte") || ends_with_ci(p, ".grace") || ends_with_ci(p, ".ichor") || ends_with_ci(p, ".py") {
                code_files = code_files + 1
            } else if ends_with_ci(p, ".md") || ends_with_ci(p, ".txt") || ends_with_ci(p, ".json") || ends_with_ci(p, ".html") || ends_with_ci(p, ".pdf") {
                doc_files = doc_files + 1
            }
        }
        i = i + 1
    }

    let total_dirs = dirs.len()
    let total_kb = total_bytes / 1024
    let seal_combined = seal_xor ^ (seal_sum * 2654435761)
    let seal_hex = to_hex12(seal_combined)
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalDirs\":$total_dirs,\"totalKb\":$total_kb,\"mediaFiles\":$media_files,\"codeFiles\":$code_files,\"docFiles\":$doc_files,\"treeSealHex\":\"$seal_hex\",\"milestone\":\"天罡地煞 · 108模块\",\"elapsedMs\":$elapsed}")
    0
}
