// grace/xuanji_grace_immortal_tribulation.grace — 璇玑 · Grace 0.3.8 《仙途渡劫》九重雷劫作品匣承压原生引擎 (36th Grace ELF · Module #135)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-immortal-tribulation <dir>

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

fn walk_tribulation(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_tribulation(full, mut files)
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
    walk_tribulation(target_dir, mut files)

    let total_files = files.len()
    var artifact_count: i64 = 0
    var visual_count: i64 = 0
    var audio_count: i64 = 0
    var scroll_count: i64 = 0
    var stray_temp: i64 = 0

    var i: i64 = 0
    while i < total_files {
        let name = files.get(i)
        if has_suffix(name, ".wasm") || has_suffix(name, ".grace") || has_suffix(name, ".ichor") {
            artifact_count = artifact_count + 1
        } else if has_suffix(name, ".png") || has_suffix(name, ".jpg") || has_suffix(name, ".webp") || has_suffix(name, ".mp4") {
            visual_count = visual_count + 1
        } else if has_suffix(name, ".wav") || has_suffix(name, ".mp3") || has_suffix(name, ".flac") {
            audio_count = audio_count + 1
        } else if has_suffix(name, ".md") || has_suffix(name, ".json") || has_suffix(name, ".txt") || has_suffix(name, ".html") {
            scroll_count = scroll_count + 1
        } else if has_suffix(name, ".tmp") || has_suffix(name, ".bak") || has_suffix(name, ".part") {
            stray_temp = stray_temp + 1
        }
        i = i + 1
    }

    var tribulation_layer: i64 = 1 + (total_files / 25)
    if tribulation_layer > 9 { tribulation_layer = 9 }
    if total_files == 0 { tribulation_layer = 1 }

    var resistance: i64 = 99 - stray_temp * 4
    if artifact_count >= 10 { resistance = resistance + 1 }
    if resistance > 100 { resistance = 100 }
    if resistance < 65 { resistance = 65 }

    var verdict = "九重圆满 · 飞升大成"
    var dao_seal = "紫微护道 · 百器归元"
    if tribulation_layer < 3 {
        verdict = "筑基蓄势 · 初引天雷"
        dao_seal = "灵台清明 · 稳固道基"
    } else if tribulation_layer < 6 {
        verdict = "金丹凝罡 · 稳渡中劫"
        dao_seal = "丹心如镜 · 雷火淬锋"
    } else if stray_temp > 0 {
        verdict = "化神涤尘 · 宜清残砂"
        dao_seal = "玄雷涤秽 · 去芜存菁"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"artifactCount\":$artifact_count,\"visualCount\":$visual_count,\"audioCount\":$audio_count,\"scrollCount\":$scroll_count,\"strayTemp\":$stray_temp,\"tribulationLayer\":$tribulation_layer,\"thunderResistance\":$resistance,\"ascensionVerdict\":\"$verdict\",\"daoSeal\":\"$dao_seal\",\"elapsedMs\":$elapsed}")
    0
}
