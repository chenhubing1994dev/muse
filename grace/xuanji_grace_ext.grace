// grace/xuanji_grace_ext.grace — 璇玑 · Grace 0.3.8 作品匣扩展名精细画像原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-ext <dir>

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

fn lower_byte(b: i64) -> i64 {
    if b >= 65 && b <= 90 { return b + 32 }
    b
}

fn ext_kind(path: str) -> i64 {
    // 0=png, 1=jpg/webp, 2=wav/mp3, 3=mp4/webm, 4=html/md/json, 5=wasm, 6=other
    let n = path.len()
    var dot: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 46 { dot = i }
        if path.byte_at(i) == 47 { dot = -1 }
        i = i + 1
    }
    if dot < 0 || dot + 1 >= n { return 6 }
    let elen = n - dot - 1
    let c0 = lower_byte(path.byte_at(dot + 1))
    let c1 = if elen >= 2 { lower_byte(path.byte_at(dot + 2)) } else { 0 }
    let c2 = if elen >= 3 { lower_byte(path.byte_at(dot + 3)) } else { 0 }
    let c3 = if elen >= 4 { lower_byte(path.byte_at(dot + 4)) } else { 0 }

    if elen == 3 && c0 == 112 && c1 == 110 && c2 == 103 { return 0 } // png
    if (elen == 3 && c0 == 106 && c1 == 112 && c2 == 103) || (elen == 4 && c0 == 119 && c1 == 101 && c2 == 98 && c3 == 112) { return 1 } // jpg/webp
    if (elen == 3 && c0 == 119 && c1 == 97 && c2 == 118) || (elen == 3 && c0 == 109 && c1 == 112 && c2 == 51) { return 2 } // wav/mp3
    if (elen == 3 && c0 == 109 && c1 == 112 && c2 == 52) || (elen == 4 && c0 == 119 && c1 == 101 && c2 == 98 && c3 == 109) { return 3 } // mp4/webm
    if (elen == 4 && c0 == 104 && c1 == 116 && c2 == 109 && c3 == 108) || (elen == 2 && c0 == 109 && c1 == 100) || (elen == 4 && c0 == 106 && c1 == 115 && c2 == 111 && c3 == 110) { return 4 } // html/md/json
    if elen == 4 && c0 == 119 && c1 == 97 && c2 == 115 && c3 == 109 { return 5 } // wasm
    6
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
    var png_cnt: i64 = 0; var png_b: i64 = 0
    var jpg_cnt: i64 = 0; var jpg_b: i64 = 0
    var wav_cnt: i64 = 0; var wav_b: i64 = 0
    var mp4_cnt: i64 = 0; var mp4_b: i64 = 0
    var doc_cnt: i64 = 0; var doc_b: i64 = 0
    var wasm_cnt: i64 = 0; var wasm_b: i64 = 0
    var other_cnt: i64 = 0; var other_b: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            let k = ext_kind(p)
            if k == 0 { png_cnt = png_cnt + 1; png_b = png_b + sz }
            else if k == 1 { jpg_cnt = jpg_cnt + 1; jpg_b = jpg_b + sz }
            else if k == 2 { wav_cnt = wav_cnt + 1; wav_b = wav_b + sz }
            else if k == 3 { mp4_cnt = mp4_cnt + 1; mp4_b = mp4_b + sz }
            else if k == 4 { doc_cnt = doc_cnt + 1; doc_b = doc_b + sz }
            else if k == 5 { wasm_cnt = wasm_cnt + 1; wasm_b = wasm_b + sz }
            else { other_cnt = other_cnt + 1; other_b = other_b + sz }
        }
        i = i + 1
    }

    var top_ext = "none"
    var top_b: i64 = -1
    if png_b > top_b { top_b = png_b; top_ext = "png" }
    if jpg_b > top_b { top_b = jpg_b; top_ext = "jpg/webp" }
    if wav_b > top_b { top_b = wav_b; top_ext = "wav/mp3" }
    if mp4_b > top_b { top_b = mp4_b; top_ext = "mp4/webm" }
    if doc_b > top_b { top_b = doc_b; top_ext = "html/md/json" }
    if wasm_b > top_b { top_b = wasm_b; top_ext = "wasm" }
    if other_b > top_b { top_b = other_b; top_ext = "other" }
    if total_files == 0 { top_ext = "none"; top_b = 0 }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"pngCount\":$png_cnt,\"jpgCount\":$jpg_cnt,\"wavCount\":$wav_cnt,\"mp4Count\":$mp4_cnt,\"docCount\":$doc_cnt,\"wasmCount\":$wasm_cnt,\"otherCount\":$other_cnt,\"topExt\":\"$top_ext\",\"topBytes\":$top_b,\"elapsedMs\":$elapsed}")
    0
}
