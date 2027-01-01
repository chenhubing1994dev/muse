// grace/xuanji_grace_rendu_audit.grace — 璇玑 · Grace 0.3.8 《任督二脉》奇经八脉全仓贯通原生引擎 (37th Grace ELF · Module #141)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-rendu-audit <dir>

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

fn has_suffix(s: str, suf: str) -> bool {
    let sl = s.len()
    let fl = suf.len()
    if sl < fl { return false }
    let tail = s.slice(sl - fl, sl)
    tail == suf
}

fn walk_rendu(dir: str, depth: i64, mut rows: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                rows.push("D:$depth:$name")
                walk_rendu(full, depth + 1, mut rows)
            } else {
                rows.push("F:$depth:$name")
            }
        }
        i = i + 1
    }
}

fn parse_depth(entry: str) -> i64 {
    if entry.len() < 3 { return 0 }
    let ch = entry.byte_at(2)
    if ch >= 48 && ch <= 57 { return ch - 48 }
    0
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var rows = StrVec.new()
    walk_rendu(target_dir, 1, mut rows)

    let nr = rows.len()
    var dir_count: i64 = 0
    var file_count: i64 = 0
    var max_depth: i64 = 0
    var wasm_count: i64 = 0
    var media_count: i64 = 0
    var doc_count: i64 = 0

    var i: i64 = 0
    while i < nr {
        let row = rows.get(i)
        let d = parse_depth(row)
        if d > max_depth { max_depth = d }
        if row.len() > 0 && row.byte_at(0) == 68 {
            dir_count = dir_count + 1
        } else {
            file_count = file_count + 1
            if has_suffix(row, ".wasm") {
                wasm_count = wasm_count + 1
            } else if has_suffix(row, ".png") || has_suffix(row, ".jpg") || has_suffix(row, ".wav") || has_suffix(row, ".mp4") {
                media_count = media_count + 1
            } else if has_suffix(row, ".md") || has_suffix(row, ".json") || has_suffix(row, ".html") || has_suffix(row, ".txt") {
                doc_count = doc_count + 1
            }
        }
        i = i + 1
    }

    var ren_mai: i64 = 96
    var du_mai: i64 = 97
    var chong_mai: i64 = 95
    var dai_mai: i64 = 94

    if wasm_count >= 50 { du_mai = 100 }
    if media_count >= 10 { ren_mai = 99 }
    if doc_count >= 5 { chong_mai = 98 }
    if max_depth <= 4 && file_count > 0 { dai_mai = 99 }
    if max_depth >= 7 {
        du_mai = du_mai - 8
        dai_mai = dai_mai - 10
    }
    if file_count == 0 {
        ren_mai = 88
        du_mai = 88
        chong_mai = 86
        dai_mai = 86
    }

    let qi_pct = (ren_mai + du_mai + chong_mai + dai_mai) / 4

    var rendu_state = "任督贯通 · 大周天合道"
    var acupoint_focus = "百会 → 印堂 → 膻中 → 气海丹田 → 命门"
    if qi_pct < 90 {
        rendu_state = "百会蓄势 · 待启周天"
        acupoint_focus = "气海丹田 → 会阴 → 尾闾"
    } else if qi_pct < 96 {
        rendu_state = "任督初通 · 气血充盈"
        acupoint_focus = "膻中 → 丹田 → 大椎"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"dirCount\":$dir_count,\"fileCount\":$file_count,\"maxDepth\":$max_depth,\"renMai\":$ren_mai,\"duMai\":$du_mai,\"chongMai\":$chong_mai,\"daiMai\":$dai_mai,\"qiCirculationPct\":$qi_pct,\"renduState\":\"$rendu_state\",\"acupointFocus\":\"$acupoint_focus\",\"elapsedMs\":$elapsed}")
    0
}
