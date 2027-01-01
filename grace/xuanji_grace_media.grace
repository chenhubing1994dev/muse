// grace/xuanji_grace_media.grace — 璇玑 · Grace 0.3.8 作品匣四维媒介产能雷达原生引擎 (25th Grace ELF · 98模块)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-media <dir>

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

    var files = StrVec.new()
    walk_files(target_dir, mut files)

    var total_files: i64 = 0
    var visual_count: i64 = 0
    var visual_bytes: i64 = 0
    var audio_count: i64 = 0
    var audio_bytes: i64 = 0
    var engine_count: i64 = 0
    var engine_bytes: i64 = 0
    var doc_count: i64 = 0
    var doc_bytes: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            if ends_with_ci(p, ".png") || ends_with_ci(p, ".jpg") || ends_with_ci(p, ".jpeg") || ends_with_ci(p, ".webp") || ends_with_ci(p, ".svg") {
                visual_count = visual_count + 1
                visual_bytes = visual_bytes + sz
            } else if ends_with_ci(p, ".wav") || ends_with_ci(p, ".mp3") || ends_with_ci(p, ".flac") || ends_with_ci(p, ".ogg") {
                audio_count = audio_count + 1
                audio_bytes = audio_bytes + sz
            } else if ends_with_ci(p, ".wasm") || ends_with_ci(p, ".mp4") || ends_with_ci(p, ".webm") {
                engine_count = engine_count + 1
                engine_bytes = engine_bytes + sz
            } else {
                doc_count = doc_count + 1
                doc_bytes = doc_bytes + sz
            }
        }
        i = i + 1
    }

    var signature = "均衡工坊"
    if total_files > 0 {
        if visual_count * 2 >= total_files {
            signature = "丹青画坊"
        } else if audio_count * 2 >= total_files {
            signature = "雅乐声坊"
        } else if engine_count * 2 >= total_files {
            signature = "微擎工坊"
        } else if doc_count * 2 >= total_files {
            signature = "文史书斋"
        }
    }

    let visual_kb = visual_bytes / 1024
    let audio_kb = audio_bytes / 1024
    let engine_kb = engine_bytes / 1024
    let doc_kb = doc_bytes / 1024
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"visualCount\":$visual_count,\"visualKb\":$visual_kb,\"audioCount\":$audio_count,\"audioKb\":$audio_kb,\"engineCount\":$engine_count,\"engineKb\":$engine_kb,\"docCount\":$doc_count,\"docKb\":$doc_kb,\"signature\":\"$signature\",\"elapsedMs\":$elapsed}")
    0
}
