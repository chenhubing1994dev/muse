// grace/xuanji_grace_index.grace — 璇玑 · Grace 0.3.8 WyHash (>20 GB/s) 工作区极速索引与全文片段检索引擎
// Capability firewall: strictly fs.Read only (zero disk writes)

use std.sys
use std.fs
use std.hash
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
        } else if ch == 10 {
            out = "$out "
        } else if ch == 13 {
            out = "$out "
        } else if ch == 9 {
            out = "$out "
        } else if ch >= 32 {
            let sub = s.slice(i, i + 1)
            out = "$out$sub"
        }
        i = i + 1
    }
    out
}

fn hex_nibble(n: i64) -> str {
    let hex = "0123456789abcdef"
    let idx = n & 15
    hex.slice(idx, idx + 1)
}

fn hex16(v: i64) -> str {
    var out = ""
    var shift: i64 = 60
    while shift >= 0 {
        let nib = hex_nibble((v >> shift) & 15)
        out = "$out$nib"
        shift = shift - 4
    }
    out
}

fn ends_with(s: str, suf: str) -> bool {
    let sn = s.len()
    let fn_len = suf.len()
    if fn_len > sn { return false }
    let start = sn - fn_len
    var i: i64 = 0
    while i < fn_len {
        if s.byte_at(start + i) != suf.byte_at(i) { return false }
        i = i + 1
    }
    true
}

fn find_substr(hay: str, needle: str) -> i64 {
    let hn = hay.len()
    let nn = needle.len()
    if nn == 0 { return 0 }
    if nn > hn { return -1 }
    let first = needle.byte_at(0)
    var i: i64 = 0
    let limit = hn - nn
    while i <= limit {
        if hay.byte_at(i) == first {
            var j: i64 = 1
            var ok = true
            while j < nn {
                if hay.byte_at(i + j) != needle.byte_at(j) {
                    ok = false
                    break
                }
                j = j + 1
            }
            if ok { return i }
        }
        i = i + 1
    }
    -1
}

fn basename(path: str) -> str {
    let n = path.len()
    var last: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 47 { last = i }
        i = i + 1
    }
    if last >= 0 && last + 1 < n {
        return path.slice(last + 1, n)
    }
    path.slice(0, n)
}

fn classify_file(name_lo: str) -> i64 {
    // 0=doc/text, 1=image, 2=audio, 3=video, 4=other
    if ends_with(name_lo, ".md") || ends_with(name_lo, ".txt") || ends_with(name_lo, ".json") ||
       ends_with(name_lo, ".html") || ends_with(name_lo, ".htm") || ends_with(name_lo, ".csv") ||
       ends_with(name_lo, ".pdf") || ends_with(name_lo, ".docx") || ends_with(name_lo, ".log") ||
       ends_with(name_lo, ".yaml") || ends_with(name_lo, ".yml") || ends_with(name_lo, ".toml") {
        return 0
    }
    if ends_with(name_lo, ".png") || ends_with(name_lo, ".jpg") || ends_with(name_lo, ".jpeg") ||
       ends_with(name_lo, ".webp") || ends_with(name_lo, ".svg") || ends_with(name_lo, ".gif") {
        return 1
    }
    if ends_with(name_lo, ".wav") || ends_with(name_lo, ".mp3") || ends_with(name_lo, ".flac") ||
       ends_with(name_lo, ".ogg") || ends_with(name_lo, ".m4a") {
        return 2
    }
    if ends_with(name_lo, ".mp4") || ends_with(name_lo, ".webm") || ends_with(name_lo, ".mkv") ||
       ends_with(name_lo, ".mov") {
        return 3
    }
    4
}

fn is_plain_text(name_lo: str) -> bool {
    ends_with(name_lo, ".md") || ends_with(name_lo, ".txt") || ends_with(name_lo, ".json") ||
    ends_with(name_lo, ".html") || ends_with(name_lo, ".htm") || ends_with(name_lo, ".csv") ||
    ends_with(name_lo, ".log") || ends_with(name_lo, ".yaml") || ends_with(name_lo, ".yml") ||
    ends_with(name_lo, ".toml")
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
    var query = ""
    if argc > 3 && sys.arg(2) == "--query" {
        query = sys.arg(3)
    } else if argc > 2 && sys.arg(2) != "--query" {
        query = sys.arg(2)
    }
    let q_lo = str.to_lower(query)

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let n = files.len()
    var total_bytes: i64 = 0
    var docs_count: i64 = 0
    var images_count: i64 = 0
    var audio_count: i64 = 0
    var video_count: i64 = 0
    var other_count: i64 = 0
    var matched_count: i64 = 0
    var acc_hash: i64 = 73856093
    var matches_json = ""

    var i: i64 = 0
    while i < n {
        let path = files.get(i)
        let sz = fs.file_size(path)
        if sz >= 0 {
            total_bytes = total_bytes + sz
            let name = basename(path)
            let name_lo = str.to_lower(name)
            let kind = classify_file(name_lo)
            if kind == 0 { docs_count = docs_count + 1 }
            else if kind == 1 { images_count = images_count + 1 }
            else if kind == 2 { audio_count = audio_count + 1 }
            else if kind == 3 { video_count = video_count + 1 }
            else { other_count = other_count + 1 }

            // Ultra-fast >20 GB/s WyHash digest mixing (read bytes up to 2 MB, else mix path+size)
            if sz <= 2097152 {
                let raw = fs.read_bytes(path)
                let h = hash.wyhash_bytes(raw, acc_hash)
                acc_hash = hash.wyhash_u64(h ^ sz, acc_hash)
            } else {
                let h = hash.wyhash_str(path, acc_hash)
                acc_hash = hash.wyhash_u64(h ^ sz, acc_hash)
            }

            if q_lo.len() > 0 && matched_count < 16 {
                var match_in = ""
                var snippet = ""
                if find_substr(name_lo, q_lo) >= 0 {
                    match_in = "filename"
                    snippet = name.slice(0, name.len())
                } else if sz > 0 && sz <= 524288 && is_plain_text(name_lo) {
                    let txt = fs.read_text(path)
                    let txt_lo = str.to_lower(txt)
                    let pos = find_substr(txt_lo, q_lo)
                    if pos >= 0 {
                        match_in = "content"
                        let s0 = if pos > 18 { pos - 18 } else { 0 }
                        let s1 = if pos + q_lo.len() + 42 < txt.len() { pos + q_lo.len() + 42 } else { txt.len() }
                        snippet = txt.slice(s0, s1)
                    }
                }
                if match_in.len() > 0 {
                    let jname = json_escape(name)
                    let jsnip = json_escape(snippet)
                    let entry = "{\"name\":\"$jname\",\"size_bytes\":$sz,\"match_in\":\"$match_in\",\"snippet\":\"$jsnip\"}"
                    if matched_count > 0 {
                        matches_json = "$matches_json,$entry"
                    } else {
                        matches_json = entry
                    }
                    matched_count = matched_count + 1
                }
            }
        }
        i = i + 1
    }

    let wy_hex = hex16(acc_hash)
    let elapsed = time.unix_ms() - t0
    let jdir = json_escape(target_dir)
    let jq = json_escape(query)
    println("{\"engine\":\"grace-0.3.8-wyhash\",\"dir\":\"$jdir\",\"query\":\"$jq\",\"total_files\":$n,\"total_bytes\":$total_bytes,\"docs_count\":$docs_count,\"images_count\":$images_count,\"audio_count\":$audio_count,\"video_count\":$video_count,\"other_count\":$other_count,\"matched_count\":$matched_count,\"wyhash_digest\":\"$wy_hex\",\"matches\":[$matches_json],\"elapsed_ms\":$elapsed}")
    0
}
