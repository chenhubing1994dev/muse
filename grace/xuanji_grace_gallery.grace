// grace/xuanji_grace_gallery.grace — 璇玑 · Grace 0.3.8 宋韵离线画廊直出引擎
// Drop-in replacement for xuanji-gallery-gen (9x smaller native ELF, zero-LLVM)

use std.sys
use std.fs
use std.time
use std.str
use std.collections

fn lower_ext(name: str) -> str {
    let n = name.len()
    var dot: i64 = -1
    var i: i64 = n - 1
    while i >= 0 {
        if name.byte_at(i) == 46 {
            dot = i
            break
        }
        i = i - 1
    }
    if dot < 0 || dot + 1 >= n { return "" }
    str.to_lower(name.slice(dot + 1, n))
}

fn json_escape(s: str) -> str {
    var out = ""
    var i: i64 = 0
    while i < s.len() {
        let ch = s.byte_at(i)
        if ch == 92 { out = "$out\\\\" }
        else if ch == 34 { out = "$out\\\"" }
        else {
            let c = s.slice(i, i + 1)
            out = "$out$c"
        }
        i = i + 1
    }
    out
}

fn html_escape(s: str) -> str {
    var out = ""
    var i: i64 = 0
    while i < s.len() {
        let ch = s.byte_at(i)
        if ch == 60 { out = "$out&lt;" }
        else if ch == 62 { out = "$out&gt;" }
        else if ch == 38 { out = "$out&amp;" }
        else if ch == 34 { out = "$out&quot;" }
        else {
            let c = s.slice(i, i + 1)
            out = "$out$c"
        }
        i = i + 1
    }
    out
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let dir = if sys.argc() > 1 { sys.arg(1) } else { "." }
    let out_path = "$dir/xuanji-atelier-gallery.html"

    var total_count: i64 = 0
    var image_count: i64 = 0
    var media_count: i64 = 0
    var cards = ""

    if fs.exists(dir) && fs.is_dir(dir) {
        let entries = fs.list_dir(dir)
        var i: i64 = 0
        while i < entries.len() {
            let name = entries.get(i)
            let full = "$dir/$name"
            if !fs.is_dir(full) && name != "xuanji-atelier-gallery.html" {
                let ext = lower_ext(name)
                let sz = fs.file_size(full)
                let kb = if sz > 0 { (sz + 1023) / 1024 } else { 0 }
                let safe_name = html_escape(name)
                total_count = total_count + 1
                if ext == "png" || ext == "jpg" || ext == "jpeg" || ext == "webp" || ext == "svg" || ext == "gif" {
                    image_count = image_count + 1
                    cards = "$cards<article class=\"card\"><img src=\"$safe_name\" loading=\"lazy\" alt=\"$safe_name\"/><div class=\"meta\"><b>$safe_name</b><span>$kb KB</span></div></article>"
                } else if ext == "mp4" || ext == "webm" || ext == "mov" || ext == "mp3" || ext == "wav" {
                    media_count = media_count + 1
                    cards = "$cards<article class=\"card\"><div class=\"badge\">音视频 · $ext</div><div class=\"meta\"><b>$safe_name</b><span>$kb KB</span></div></article>"
                } else {
                    cards = "$cards<article class=\"card\"><div class=\"badge\">归档 · $ext</div><div class=\"meta\"><b>$safe_name</b><span>$kb KB</span></div></article>"
                }
            }
            i = i + 1
        }
    }

    let html = "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"/><title>璇玑 · 宋韵作品画廊 (Grace 0.3.8)</title><style>body{margin:0;padding:32px;background:#f6f1e7;color:#1f2b27;font-family:system-ui,sans-serif}h1{margin:0 0 8px;font-size:24px;letter-spacing:.12em;color:#2c4a3e}p{margin:0 0 24px;color:#5a6b63;font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}.card{background:#fffdf8;border:1px solid rgba(201,169,106,.45);border-radius:12px;overflow:hidden;box-shadow:0 4px 12px rgba(31,43,39,.06)}.card img{width:100%;height:160px;object-fit:cover;display:block}.badge{height:100px;display:grid;place-items:center;background:#efe7d8;color:#3f6659;font-weight:600}.meta{padding:10px 12px;display:flex;justify-content:space-between;gap:8px;font-size:12px}.meta b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}</style></head><body><h1>璇玑 · 宋韵作品画廊</h1><p>Grace 0.3.8 原生直出 · 共 $total_count 件（图像 $image_count · 音视频 $media_count）</p><main class=\"grid\">$cards</main></body></html>"
    fs.write_text(out_path, html)

    let elapsed = time.unix_ms() - t0
    let esc_out = json_escape(out_path)
    println("{\"engine\":\"grace-0.3.8-gallery\",\"output_path\":\"$esc_out\",\"total_count\":$total_count,\"image_count\":$image_count,\"media_count\":$media_count,\"elapsed_ms\":$elapsed}")
    0
}
