// grace/xuanji_grace_wuxing_harmony.grace — 璇玑 · Grace 0.3.8 《融会贯通》五行生克·山海武道仙医总纲原生引擎 (39th Grace ELF · Module #145)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-wuxing-harmony <dir>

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

fn walk_wuxing(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_wuxing(full, mut files)
            } else {
                files.push(name)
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
    walk_wuxing(target_dir, mut files)

    let total = files.len()
    var wood: i64 = 0
    var fire: i64 = 0
    var earth: i64 = 0
    var metal: i64 = 0
    var water: i64 = 0

    var i: i64 = 0
    while i < total {
        let name = files.get(i)
        if has_suffix(name, ".grace") || has_suffix(name, ".ts") || has_suffix(name, ".svelte") || has_suffix(name, ".js") {
            wood = wood + 1
        } else if has_suffix(name, ".mp4") || has_suffix(name, ".webm") || has_suffix(name, ".ichor") {
            fire = fire + 1
        } else if has_suffix(name, ".md") || has_suffix(name, ".json") || has_suffix(name, ".html") || has_suffix(name, ".txt") {
            earth = earth + 1
        } else if has_suffix(name, ".wasm") || has_suffix(name, ".rs") || has_suffix(name, ".css") {
            metal = metal + 1
        } else {
            water = water + 1
        }
        i = i + 1
    }

    var dom_elem = "金（白虎·商音·呬字·太虚剑心）"
    var dom_cnt = metal
    if wood > dom_cnt { dom_cnt = wood; dom_elem = "木（青龙·角音·嘘字·易筋生发）" }
    if fire > dom_cnt { dom_cnt = fire; dom_elem = "火（朱雀·徵音·呵字·离火丹心）" }
    if earth > dom_cnt { dom_cnt = earth; dom_elem = "土（麒麟·宫音·呼字·太极固本）" }
    if water > dom_cnt { dom_cnt = water; dom_elem = "水（玄武·羽音·吹字·玄冥归元）" }

    var active_elems: i64 = 0
    if wood > 0 { active_elems = active_elems + 1 }
    if fire > 0 { active_elems = active_elems + 1 }
    if earth > 0 { active_elems = active_elems + 1 }
    if metal > 0 { active_elems = active_elems + 1 }
    if water > 0 { active_elems = active_elems + 1 }

    let harmony_score = 80 + active_elems * 4
    var wuxing_cycle = "五行相生 · 融会贯通"
    if active_elems < 3 {
        wuxing_cycle = "初具三才 · 渐成五行"
    } else if active_elems < 5 {
        wuxing_cycle = "四象和鸣 · 待补中宫"
    }

    let grand_mantra = "山海定象 · 功夫行气 · 仙术凝神 · 道医固本"
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total,\"wood\":$wood,\"fire\":$fire,\"earth\":$earth,\"metal\":$metal,\"water\":$water,\"harmonyScore\":$harmony_score,\"wuxingCycle\":\"$wuxing_cycle\",\"dominantElement\":\"$dom_elem\",\"grandMantra\":\"$grand_mantra\",\"elapsedMs\":$elapsed}")
    0
}
