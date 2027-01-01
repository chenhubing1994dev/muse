// grace/xuanji_grace_prefix.grace — 璇玑 · Grace 0.3.8 作品匣命名谱系与前缀归族原生引擎 (22nd Grace ELF · 92模块)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-prefix <dir>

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

fn basename_of(path: str) -> str {
    let n = path.len()
    var last_slash: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 47 {
            last_slash = i
        }
        i = i + 1
    }
    if last_slash >= 0 && last_slash + 1 < n {
        return path.slice(last_slash + 1, n)
    }
    path.slice(0, n)
}

fn starts_with_ci(s: str, pref: str) -> bool {
    let sl = s.len()
    let pl = pref.len()
    if sl < pl { return false }
    var i: i64 = 0
    while i < pl {
        var a = s.byte_at(i)
        var b = pref.byte_at(i)
        if a >= 65 && a <= 90 { a = a + 32 }
        if b >= 65 && b <= 90 { b = b + 32 }
        if a != b { return false }
        i = i + 1
    }
    true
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
    var grace_count: i64 = 0
    var ichor_count: i64 = 0
    var audio_count: i64 = 0
    var doc_count: i64 = 0
    var other_count: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let base = basename_of(p)
        total_files = total_files + 1
        if starts_with_ci(base, "xuanji-grace") || starts_with_ci(base, "xuanji_grace") {
            grace_count = grace_count + 1
        } else if starts_with_ci(base, "xuanji-ichor") || starts_with_ci(base, "xuanji_") {
            ichor_count = ichor_count + 1
        } else if starts_with_ci(base, "wuyin") || ends_with_ci(base, ".wav") || ends_with_ci(base, ".mp3") {
            audio_count = audio_count + 1
        } else if ends_with_ci(base, ".md") || ends_with_ci(base, ".html") || ends_with_ci(base, ".json") || ends_with_ci(base, ".txt") {
            doc_count = doc_count + 1
        } else {
            other_count = other_count + 1
        }
        i = i + 1
    }

    var top_family = "杂项"
    var best = other_count
    if grace_count >= best {
        best = grace_count
        top_family = "Grace谱系"
    }
    if ichor_count >= best {
        best = ichor_count
        top_family = "神血谱系"
    }
    if audio_count >= best {
        best = audio_count
        top_family = "五音声律"
    }
    if doc_count >= best {
        best = doc_count
        top_family = "文稿画廊"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"graceCount\":$grace_count,\"ichorCount\":$ichor_count,\"audioCount\":$audio_count,\"docCount\":$doc_count,\"otherCount\":$other_count,\"topFamily\":\"$top_family\",\"elapsedMs\":$elapsed}")
    0
}
