// grace/xuanji_grace_archive_risk.grace — 璇玑 · Grace 0.3.8 归档合规与杂项隐患扫描原生引擎 (29th Grace ELF · Module #105)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Enforces Xuanji zero-zip / zero-temp hygiene across outputs directory
// Usage: xuanji-grace-archive-risk <dir>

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

fn lower_byte(c: i64) -> i64 {
    if c >= 65 && c <= 90 { return c + 32 }
    c
}

fn ends_with_ci(s: str, suf: str) -> bool {
    let sn = s.len()
    let pn = suf.len()
    if sn < pn { return false }
    var i: i64 = 0
    while i < pn {
        if lower_byte(s.byte_at(sn - pn + i)) != lower_byte(suf.byte_at(i)) {
            return false
        }
        i = i + 1
    }
    true
}

fn walk_all(dir: str, mut files: StrVec, mut hidden_items: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 {
            if name.byte_at(0) == 46 {
                hidden_items.push(name)
            } else {
                let full = "$dir/$name"
                if fs.is_dir(full) {
                    walk_all(full, mut files, mut hidden_items)
                } else {
                    files.push(full)
                }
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
    var hidden_items = StrVec.new()
    walk_all(target_dir, mut files, mut hidden_items)

    let nf = files.len()
    var total_files: i64 = 0
    var zip_count: i64 = 0
    var temp_count: i64 = 0
    var huge_count: i64 = 0
    var i: i64 = 0
    while i < nf {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            if ends_with_ci(p, ".zip") || ends_with_ci(p, ".rar") || ends_with_ci(p, ".7z") || ends_with_ci(p, ".tar") || ends_with_ci(p, ".gz") {
                zip_count = zip_count + 1
            }
            if ends_with_ci(p, ".tmp") || ends_with_ci(p, ".bak") || ends_with_ci(p, ".swp") || ends_with_ci(p, ".part") || ends_with_ci(p, "~") {
                temp_count = temp_count + 1
            }
            if sz >= 52428800 {
                huge_count = huge_count + 1
            }
        }
        i = i + 1
    }

    let hidden_count = hidden_items.len()
    var risk_score: i64 = zip_count * 25 + temp_count * 10 + huge_count * 15 + hidden_count * 3
    if risk_score > 100 { risk_score = 100 }

    var verdict = "清净无瑕"
    if zip_count > 0 {
        verdict = "含压缩包违例"
    } else if risk_score >= 30 {
        verdict = "待清理隐患"
    } else if risk_score > 0 {
        verdict = "轻微杂项"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"zipCount\":$zip_count,\"tempCount\":$temp_count,\"hugeCount\":$huge_count,\"hiddenCount\":$hidden_count,\"riskScore\":$risk_score,\"verdict\":\"$verdict\",\"elapsedMs\":$elapsed}")
    0
}
