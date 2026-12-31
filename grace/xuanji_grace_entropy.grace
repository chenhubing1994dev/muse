// grace/xuanji_grace_entropy.grace — 璇玑 · Grace 0.3.8 作品匣字节熵态与密实度感知原生引擎 (21st Grace ELF · 90模块)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-entropy <dir>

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

fn popcount64(mut x: i64) -> i64 {
    var c: i64 = 0
    var k: i64 = 0
    while k < 64 {
        if (x & 1) != 0 {
            c = c + 1
        }
        x = x >> 1
        k = k + 1
    }
    c
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    walk_files(target_dir, mut files)

    var total_files: i64 = 0
    var binary_packed: i64 = 0
    var structured_text: i64 = 0
    var low_entropy: i64 = 0
    var empty_files: i64 = 0
    var sum_diversity: i64 = 0
    var sampled_files: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            if sz == 0 {
                empty_files = empty_files + 1
            } else {
                let raw = fs.read_text(p)
                let rlen = raw.len()
                if rlen == 0 {
                    // Null-prefixed binary (e.g. .wasm)
                    binary_packed = binary_packed + 1
                    sum_diversity = sum_diversity + 56
                    sampled_files = sampled_files + 1
                } else {
                    var lim = rlen
                    if lim > 512 { lim = 512 }
                    var mask: i64 = 0
                    var printable: i64 = 0
                    var j: i64 = 0
                    while j < lim {
                        let ch = raw.byte_at(j)
                        let bit_idx = ch & 63
                        mask = mask | (1 << bit_idx)
                        if (ch >= 32 && ch <= 126) || ch == 9 || ch == 10 || ch == 13 {
                            printable = printable + 1
                        }
                        j = j + 1
                    }
                    let div = popcount64(mask)
                    sum_diversity = sum_diversity + div
                    sampled_files = sampled_files + 1
                    if printable * 100 < lim * 75 {
                        binary_packed = binary_packed + 1
                    } else if div < 14 {
                        low_entropy = low_entropy + 1
                    } else {
                        structured_text = structured_text + 1
                    }
                }
            }
        }
        i = i + 1
    }

    var avg_div: i64 = 0
    if sampled_files > 0 {
        avg_div = (sum_diversity * 100) / (sampled_files * 64)
    }

    var status = "均衡"
    if total_files > 0 && binary_packed * 2 >= total_files {
        status = "高密"
    } else if total_files > 0 && structured_text * 2 >= total_files {
        status = "文稿主"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"binaryPacked\":$binary_packed,\"structuredText\":$structured_text,\"lowEntropy\":$low_entropy,\"emptyFiles\":$empty_files,\"avgDiversity\":$avg_div,\"status\":\"$status\",\"elapsedMs\":$elapsed}")
    0
}
