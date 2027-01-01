// grace/xuanji_grace_daoyi_sanbao.grace — 璇玑 · Grace 0.3.8 《道医三宝》精气神全息脉象原生引擎 (38th Grace ELF · Module #143)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-daoyi-sanbao <dir>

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

fn walk_sanbao(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_sanbao(full, mut files)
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
    walk_sanbao(target_dir, mut files)

    let total = files.len()
    var jing_assets: i64 = 0
    var qi_engines: i64 = 0
    var shen_works: i64 = 0

    var i: i64 = 0
    while i < total {
        let name = files.get(i)
        if has_suffix(name, ".wasm") || has_suffix(name, ".wav") || has_suffix(name, ".mp3") || has_suffix(name, ".grace") {
            qi_engines = qi_engines + 1
        } else if has_suffix(name, ".mp4") || has_suffix(name, ".png") || has_suffix(name, ".md") || has_suffix(name, ".html") {
            shen_works = shen_works + 1
        } else {
            jing_assets = jing_assets + 1
        }
        i = i + 1
    }

    var jing_score: i64 = 88 + (jing_assets / 5)
    var qi_score: i64 = 88 + (qi_engines / 8)
    var shen_score: i64 = 88 + (shen_works / 5)
    if jing_score > 100 { jing_score = 100 }
    if qi_score > 100 { qi_score = 100 }
    if shen_score > 100 { shen_score = 100 }
    if total == 0 {
        jing_score = 86
        qi_score = 86
        shen_score = 86
    }

    var sanbao_state = "精满 · 气足 · 神旺"
    var liuzijue = "呼培脾土 · 呬清肺金 · 嘘疏肝木 · 呵养心火 · 吹固肾水 · 嘻理三焦"
    var classic_quote = "《黄帝内经》：恬淡虚无，真气从之，精神内守，病安从来。"
    if qi_score < jing_score && qi_score < shen_score {
        sanbao_state = "精足神清 · 宜行气导引"
        classic_quote = "《黄庭经》：呼吸元气以求仙，吐故纳新通百脉。"
    } else if shen_score < jing_score {
        sanbao_state = "精气充沛 · 宜凝神守一"
        classic_quote = "《抱朴子》：上药三品，神与气精，存神固气。"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total,\"jingAssets\":$jing_assets,\"qiEngines\":$qi_engines,\"shenWorks\":$shen_works,\"jingScore\":$jing_score,\"qiScore\":$qi_score,\"shenScore\":$shen_score,\"sanbaoState\":\"$sanbao_state\",\"liuzijueAdvice\":\"$liuzijue\",\"daoyiClassicQuote\":\"$classic_quote\",\"elapsedMs\":$elapsed}")
    0
}
