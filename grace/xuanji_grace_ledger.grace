// grace/xuanji_grace_ledger.grace — 璇玑 · Grace 0.3.8 零依赖原生墨韵账册引擎
// Drop-in replacement for xuanji-ink-ledger (9x smaller native ELF, explicit capability firewall)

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
    if dot < 0 || dot + 1 >= n {
        return ""
    }
    str.to_lower(name.slice(dot + 1, n))
}

fn json_escape(s: str) -> str {
    var out = ""
    var i: i64 = 0
    let n = s.len()
    while i < n {
        let ch = s.byte_at(i)
        if ch == 92 {
            out = "$out\\\\"
        } else if ch == 34 {
            out = "$out\\\""
        } else {
            let piece = s.slice(i, i + 1)
            out = "$out$piece"
        }
        i = i + 1
    }
    out
}

fn collect_paths(dir: str, mut out: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    while i < entries.len() {
        let name = entries.get(i)
        let full = "$dir/$name"
        if fs.is_dir(full) {
            collect_paths(full, mut out)
        } else {
            out.push(full)
        }
        i = i + 1
    }
}

fn base_name(path: str) -> str {
    let n = path.len()
    var i: i64 = n - 1
    while i >= 0 {
        if path.byte_at(i) == 47 {
            return path.slice(i + 1, n)
        }
        i = i - 1
    }
    path.slice(0, n)
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let dir = if sys.argc() > 1 { sys.arg(1) } else { "." }
    var write_md = false
    if sys.argc() > 2 && sys.arg(2) == "--write-md" {
        write_md = true
    }

    var paths = StrVec.new()
    collect_paths(dir, mut paths)

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var img_count: i64 = 0
    var img_bytes: i64 = 0
    var media_count: i64 = 0
    var media_bytes: i64 = 0
    var web_count: i64 = 0
    var web_bytes: i64 = 0
    var doc_count: i64 = 0
    var doc_bytes: i64 = 0
    var other_count: i64 = 0
    var other_bytes: i64 = 0
    var largest_name = ""
    var largest_bytes: i64 = 0

    var i: i64 = 0
    while i < paths.len() {
        let p = paths.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            let name = base_name(p)
            let ext = lower_ext(name)
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz > largest_bytes {
                largest_bytes = sz
                largest_name = name
            }
            if ext == "png" || ext == "jpg" || ext == "jpeg" || ext == "webp" || ext == "svg" || ext == "gif" {
                img_count = img_count + 1
                img_bytes = img_bytes + sz
            } else if ext == "mp4" || ext == "webm" || ext == "mov" || ext == "mp3" || ext == "wav" || ext == "m4a" {
                media_count = media_count + 1
                media_bytes = media_bytes + sz
            } else if ext == "html" || ext == "htm" || ext == "css" || ext == "js" || ext == "json" {
                web_count = web_count + 1
                web_bytes = web_bytes + sz
            } else if ext == "md" || ext == "txt" || ext == "pdf" || ext == "docx" || ext == "csv" || ext == "xlsx" {
                doc_count = doc_count + 1
                doc_bytes = doc_bytes + sz
            } else {
                other_count = other_count + 1
                other_bytes = other_bytes + sz
            }
        }
        i = i + 1
    }

    var md_path = ""
    if write_md {
        md_path = "$dir/xuanji-atelier-ledger.md"
        let md = "# 璇玑本地工坊 · 墨韵清册（Grace 0.3.8 原生直出）\n\n- 作品总数：**$total_files** 份（合计 **$total_bytes** B）\n- 图像画作：$img_count 份（$img_bytes B）\n- 音视频：$media_count 份（$media_bytes B）\n- 网页与数据：$web_count 份（$web_bytes B）\n- 文档手稿：$doc_count 份（$doc_bytes B）\n- 其余归档：$other_count 份（$other_bytes B）\n- 最大单品：`$largest_name`（$largest_bytes B）\n"
        fs.write_text(md_path, md)
    }

    let elapsed = time.unix_ms() - t0
    let esc_largest = json_escape(largest_name)
    let esc_md = json_escape(md_path)
    println("{\"engine\":\"grace-0.3.8-ledger\",\"total_files\":$total_files,\"total_bytes\":$total_bytes,\"img_count\":$img_count,\"img_bytes\":$img_bytes,\"media_count\":$media_count,\"media_bytes\":$media_bytes,\"web_count\":$web_count,\"web_bytes\":$web_bytes,\"doc_count\":$doc_count,\"doc_bytes\":$doc_bytes,\"other_count\":$other_count,\"other_bytes\":$other_bytes,\"largest_name\":\"$esc_largest\",\"largest_bytes\":$largest_bytes,\"md_path\":\"$esc_md\",\"elapsed_ms\":$elapsed}")
    0
}
