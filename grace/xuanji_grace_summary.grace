// grace/xuanji_grace_summary.grace — 璇玑 · Grace 0.3.8 作品匣分类体积与分布画像引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-summary <dir>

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

fn lower_ext(path: str) -> str {
    let n = path.len()
    var dot: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 46 { dot = i }
        i = i + 1
    }
    if dot >= 0 && dot + 1 < n {
        return str.to_lower(path.slice(dot + 1, n))
    }
    ""
}

fn classify_ext(ext: str) -> i64 {
    // 0=image, 1=audio, 2=video, 3=doc, 4=other
    if ext == "png" || ext == "jpg" || ext == "jpeg" || ext == "webp" || ext == "svg" || ext == "gif" {
        return 0
    }
    if ext == "wav" || ext == "mp3" || ext == "flac" || ext == "ogg" || ext == "m4a" {
        return 1
    }
    if ext == "mp4" || ext == "webm" || ext == "mov" || ext == "mkv" {
        return 2
    }
    if ext == "md" || ext == "html" || ext == "json" || ext == "txt" || ext == "csv" || ext == "pdf" {
        return 3
    }
    4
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

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var img_c: i64 = 0; var img_b: i64 = 0
    var aud_c: i64 = 0; var aud_b: i64 = 0
    var vid_c: i64 = 0; var vid_b: i64 = 0
    var doc_c: i64 = 0; var doc_b: i64 = 0
    var oth_c: i64 = 0; var oth_b: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            let cat = classify_ext(lower_ext(p))
            if cat == 0 {
                img_c = img_c + 1; img_b = img_b + sz
            } else if cat == 1 {
                aud_c = aud_c + 1; aud_b = aud_b + sz
            } else if cat == 2 {
                vid_c = vid_c + 1; vid_b = vid_b + sz
            } else if cat == 3 {
                doc_c = doc_c + 1; doc_b = doc_b + sz
            } else {
                oth_c = oth_c + 1; oth_b = oth_b + sz
            }
        }
        i = i + 1
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"elapsedMs\":$elapsed,\"categories\":{\"image\":{\"count\":$img_c,\"bytes\":$img_b},\"audio\":{\"count\":$aud_c,\"bytes\":$aud_b},\"video\":{\"count\":$vid_c,\"bytes\":$vid_b},\"doc\":{\"count\":$doc_c,\"bytes\":$doc_b},\"other\":{\"count\":$oth_c,\"bytes\":$oth_b}}}")
    0
}
