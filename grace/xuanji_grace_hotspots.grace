// grace/xuanji_grace_hotspots.grace — 璇玑 · Grace 0.3.8 目录热点与重仓雷达原生引擎 (27th Grace ELF · Module #101 / 新纪元启幕)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-hotspots <dir>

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

    var sub_dir_count: i64 = 0
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var root_files: i64 = 0
    var root_bytes: i64 = 0
    var top_dir_name = "(根目录)"
    var top_dir_files: i64 = 0
    var top_dir_bytes: i64 = 0

    if fs.exists(target_dir) && fs.is_dir(target_dir) {
        let entries = fs.list_dir(target_dir)
        let n = entries.len()
        var i: i64 = 0
        while i < n {
            let name = entries.get(i)
            if name.len() > 0 && name.byte_at(0) != 46 {
                let full = "$target_dir/$name"
                if fs.is_dir(full) {
                    sub_dir_count = sub_dir_count + 1
                    var sub_files = StrVec.new()
                    walk_files(full, mut sub_files)
                    let m = sub_files.len()
                    var j: i64 = 0
                    var sub_bytes: i64 = 0
                    var sub_count: i64 = 0
                    while j < m {
                        let sz = fs.file_size(sub_files.get(j))
                        if sz >= 0 {
                            sub_count = sub_count + 1
                            sub_bytes = sub_bytes + sz
                        }
                        j = j + 1
                    }
                    total_files = total_files + sub_count
                    total_bytes = total_bytes + sub_bytes
                    if sub_bytes > top_dir_bytes || (top_dir_bytes == 0 && sub_count > top_dir_files) {
                        top_dir_name = name
                        top_dir_files = sub_count
                        top_dir_bytes = sub_bytes
                    }
                } else {
                    let sz = fs.file_size(full)
                    if sz >= 0 {
                        root_files = root_files + 1
                        root_bytes = root_bytes + sz
                        total_files = total_files + 1
                        total_bytes = total_bytes + sz
                    }
                }
            }
            i = i + 1
        }
    }

    let total_kb = total_bytes / 1024
    let root_kb = root_bytes / 1024
    let top_dir_kb = top_dir_bytes / 1024
    let top_share_pct = if total_bytes > 0 { (top_dir_bytes * 100) / total_bytes } else { 0 }

    var profile = "均衡分布"
    if sub_dir_count == 0 {
        profile = "扁平目录"
    } else if top_share_pct >= 70 {
        profile = "高度集中"
    } else if top_share_pct >= 45 {
        profile = "单核重仓"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let top_esc = json_escape(top_dir_name)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"subDirCount\":$sub_dir_count,\"totalFiles\":$total_files,\"totalKb\":$total_kb,\"rootFiles\":$root_files,\"rootKb\":$root_kb,\"topDir\":\"$top_esc\",\"topDirFiles\":$top_dir_files,\"topDirKb\":$top_dir_kb,\"topSharePct\":$top_share_pct,\"profile\":\"$profile\",\"elapsedMs\":$elapsed}")
    0
}
