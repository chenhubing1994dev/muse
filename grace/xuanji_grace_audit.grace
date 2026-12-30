// grace/xuanji_grace_audit.grace — 璇玑 · Grace 0.3.8 硬件 SHA-NI + SSE4.2 CRC32C 作品匣全功能审计/检索/去重引擎
// Drop-in replacement for xuanji-vault-audit (default audit, --dedup, --search <query>)
// Capability firewall: explicit fs.Read + fs.Write

use std.sys
use std.fs
use std.crypto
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
            out = "$out\\n"
        } else if ch == 13 {
            out = "$out\\r"
        } else if ch == 9 {
            out = "$out\\t"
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

fn hex8(v: i64) -> str {
    var out = ""
    var shift: i64 = 28
    while shift >= 0 {
        let nib = hex_nibble((v >> shift) & 15)
        out = "$out$nib"
        shift = shift - 4
    }
    out
}

fn str_contains(hay: str, needle: str) -> bool {
    let hn = hay.len()
    let nn = needle.len()
    if nn == 0 {
        return true
    }
    if nn > hn {
        return false
    }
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
            if ok {
                return true
            }
        }
        i = i + 1
    }
    false
}

fn ends_with(s: str, suf: str) -> bool {
    let sn = s.len()
    let fn_len = suf.len()
    if fn_len > sn {
        return false
    }
    let start = sn - fn_len
    var i: i64 = 0
    while i < fn_len {
        if s.byte_at(start + i) != suf.byte_at(i) {
            return false
        }
        i = i + 1
    }
    true
}

fn is_searchable_text(name_lo: str) -> bool {
    ends_with(name_lo, ".txt") ||
    ends_with(name_lo, ".md") ||
    ends_with(name_lo, ".json") ||
    ends_with(name_lo, ".html") ||
    ends_with(name_lo, ".htm") ||
    ends_with(name_lo, ".csv") ||
    ends_with(name_lo, ".log") ||
    ends_with(name_lo, ".yaml") ||
    ends_with(name_lo, ".yml") ||
    ends_with(name_lo, ".toml") ||
    ends_with(name_lo, ".svg") ||
    ends_with(name_lo, ".xml")
}

fn basename(path: str) -> str {
    let n = path.len()
    var last: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 47 {
            last = i
        }
        i = i + 1
    }
    if last >= 0 && last + 1 < n {
        return path.slice(last + 1, n)
    }
    path.slice(0, n)
}

fn collect_files(dir: str, mut out: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) {
        return
    }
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

fn run_search(target_dir: str, query: str, t0: i64) -> i64 with fs.Read {
    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let q_lo = str.to_lower(query)
    let n = files.len()
    var matched: i64 = 0
    var items_json = ""

    var i: i64 = 0
    while i < n {
        let path = files.get(i)
        let name = basename(path)
        let name_lo = str.to_lower(name)
        let sz = fs.file_size(path)
        let mt = fs.mtime_sec(path)

        var match_in = ""
        if q_lo.len() == 0 || str_contains(name_lo, q_lo) {
            match_in = "filename"
        } else if sz > 0 && sz <= 524288 && is_searchable_text(name_lo) {
            let txt = fs.read_text(path)
            let txt_lo = str.to_lower(txt)
            if str_contains(txt_lo, q_lo) {
                match_in = "content"
            }
        }

        if match_in.len() > 0 {
            let jname = json_escape(name)
            let jpath = json_escape(path)
            let entry = "{\"name\":\"$jname\",\"path\":\"$jpath\",\"size_bytes\":$sz,\"mtime\":$mt,\"match_in\":\"$match_in\"}"
            if matched > 0 {
                items_json = "$items_json,$entry"
            } else {
                items_json = entry
            }
            matched = matched + 1
        }
        i = i + 1
    }

    let elapsed = time.unix_ms() - t0
    let jdir = json_escape(target_dir)
    let jq = json_escape(query)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$jdir\",\"query\":\"$jq\",\"items\":[$items_json],\"matched_count\":$matched,\"scanned_count\":$n,\"elapsed_ms\":$elapsed}")
    0
}

fn run_audit(target_dir: str, do_dedup: bool, t0: i64) -> i64 with fs.Read + fs.Write {
    var files = StrVec.new()
    collect_files(target_dir, mut files)

    var seen = StrVec.new()
    var file_count: i64 = 0
    var duplicate_count: i64 = 0
    var total_bytes: i64 = 0
    var reclaimable_bytes: i64 = 0
    var removed_count: i64 = 0
    var freed_bytes: i64 = 0
    var items_json = ""

    var i: i64 = 0
    let n = files.len()
    while i < n {
        let path = files.get(i)
        let sz = fs.file_size(path)
        if sz >= 0 {
            let mt = fs.mtime_sec(path)
            let name = basename(path)
            let raw = fs.read_bytes(path)
            let sha = crypto.sha256_bytes(raw)
            let crc = hex8(hash.crc32c_bytes(raw))

            var is_dup = false
            var j: i64 = 0
            let sn = seen.len()
            while j < sn {
                if seen.get(j) == sha {
                    is_dup = true
                    break
                }
                j = j + 1
            }

            if is_dup {
                duplicate_count = duplicate_count + 1
                reclaimable_bytes = reclaimable_bytes + sz
                if do_dedup {
                    if fs.remove(path) {
                        removed_count = removed_count + 1
                        freed_bytes = freed_bytes + sz
                    }
                }
            } else {
                seen.push(sha)
            }

            let jname = json_escape(name)
            let dup_str = if is_dup { "true" } else { "false" }
            let entry = "{\"name\":\"$jname\",\"size_bytes\":$sz,\"mtime\":$mt,\"sha256\":\"$sha\",\"crc32c\":\"$crc\",\"duplicate\":$dup_str}"
            if file_count > 0 {
                items_json = "$items_json,$entry"
            } else {
                items_json = entry
            }

            file_count = file_count + 1
            total_bytes = total_bytes + sz
        }
        i = i + 1
    }

    let unique_count = seen.len()
    let elapsed = time.unix_ms() - t0
    let jdir = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$jdir\",\"items\":[$items_json],\"file_count\":$file_count,\"unique_count\":$unique_count,\"duplicate_count\":$duplicate_count,\"total_bytes\":$total_bytes,\"reclaimable_bytes\":$reclaimable_bytes,\"removed_count\":$removed_count,\"freed_bytes\":$freed_bytes,\"elapsed_ms\":$elapsed}")
    0
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    if argc > 2 {
        let flag = sys.arg(2)
        if flag == "--search" {
            let query = if argc > 3 { sys.arg(3) } else { "" }
            return run_search(target_dir, query, t0)
        }
        if flag == "--dedup" {
            return run_audit(target_dir, true, t0)
        }
    }
    run_audit(target_dir, false, t0)
}
