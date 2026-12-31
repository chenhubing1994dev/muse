// grace/xuanji_grace_quota.grace — 璇玑 · Grace 0.3.8 作品匣容量配额与省空预测原生引擎 (20th Grace ELF)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-quota <dir> [quota_mb]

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

fn ends_with_ci(s: str, suf: str) -> bool {
    let sl = s.len()
    let fl = suf.len()
    if sl < fl { return false }
    var i: i64 = 0
    while i < fl {
        var a = s.byte_at(sl - fl + i)
        var b = suf.byte_at(i)
        if a >= 65 && a <= 90 { a = a + 32 }
        if b >= 65 && b <= 90 { b = b + 32 }
        if a != b { return false }
        i = i + 1
    }
    true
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
    let quota_mb: i64 = 512
    let quota_bytes: i64 = quota_mb * 1048576

    var files = StrVec.new()
    walk_files(target_dir, mut files)

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var image_bytes: i64 = 0
    var audio_bytes: i64 = 0
    var wasm_bytes: i64 = 0
    var text_bytes: i64 = 0
    var est_save_bytes: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if ends_with_ci(p, ".png") || ends_with_ci(p, ".jpg") || ends_with_ci(p, ".jpeg") || ends_with_ci(p, ".webp") {
                image_bytes = image_bytes + sz
                est_save_bytes = est_save_bytes + (sz / 10)
            } else if ends_with_ci(p, ".wav") || ends_with_ci(p, ".pcm") || ends_with_ci(p, ".mp3") {
                audio_bytes = audio_bytes + sz
                if ends_with_ci(p, ".wav") {
                    est_save_bytes = est_save_bytes + ((sz * 45) / 100)
                }
            } else if ends_with_ci(p, ".wasm") {
                wasm_bytes = wasm_bytes + sz
                est_save_bytes = est_save_bytes + ((sz * 35) / 100)
            } else if ends_with_ci(p, ".md") || ends_with_ci(p, ".json") || ends_with_ci(p, ".html") || ends_with_ci(p, ".txt") || ends_with_ci(p, ".svg") {
                text_bytes = text_bytes + sz
                est_save_bytes = est_save_bytes + ((sz * 65) / 100)
            }
        }
        i = i + 1
    }

    let total_kb = total_bytes / 1024
    let usage_pct = (total_bytes * 100) / quota_bytes
    var status = "充裕"
    if usage_pct >= 80 {
        status = "偏高"
    } else if usage_pct >= 40 {
        status = "适中"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"totalKb\":$total_kb,\"quotaMb\":$quota_mb,\"usagePct\":$usage_pct,\"imageBytes\":$image_bytes,\"audioBytes\":$audio_bytes,\"wasmBytes\":$wasm_bytes,\"textBytes\":$text_bytes,\"estSaveBytes\":$est_save_bytes,\"status\":\"$status\",\"elapsedMs\":$elapsed}")
    0
}
