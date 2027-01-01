// grace/xuanji_grace_shanhai_scroll.grace — 璇玑 · Grace 0.3.8 《山海武道仙途》灵脉功法总卷原生引擎 (33rd Grace ELF · Module #117)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-shanhai-scroll <dir>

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

fn ends_with_ci(s: str, ext: str) -> bool {
    let sl = s.len()
    let el = ext.len()
    if sl < el { return false }
    var i: i64 = 0
    while i < el {
        var a = s.byte_at(sl - el + i)
        var b = ext.byte_at(i)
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
    let n = entries.len()
    var i: i64 = 0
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

    let nf = files.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    // Five Elements mapped to Four Symbols + Central Qilin
    var wood_qinglong: i64 = 0  // Source code / scripts (生发木德)
    var fire_zhuque: i64 = 0    // Video / Audio (离火声光)
    var earth_qilin: i64 = 0    // Docs / Configs / Markdown (厚土典籍)
    var metal_baihu: i64 = 0    // Wasm / Native binaries (庚金锐器)
    var water_xuanwu: i64 = 0   // Images / Visual plates (玄水图谱)

    var i: i64 = 0
    while i < nf {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if ends_with_ci(p, ".wasm") || ends_with_ci(p, ".so") || ends_with_ci(p, ".bin") {
                metal_baihu = metal_baihu + 1
            } else if ends_with_ci(p, ".rs") || ends_with_ci(p, ".ts") || ends_with_ci(p, ".js") || ends_with_ci(p, ".svelte") || ends_with_ci(p, ".py") || ends_with_ci(p, ".grace") || ends_with_ci(p, ".ichor") {
                wood_qinglong = wood_qinglong + 1
            } else if ends_with_ci(p, ".mp4") || ends_with_ci(p, ".wav") || ends_with_ci(p, ".mp3") || ends_with_ci(p, ".webm") {
                fire_zhuque = fire_zhuque + 1
            } else if ends_with_ci(p, ".png") || ends_with_ci(p, ".jpg") || ends_with_ci(p, ".jpeg") || ends_with_ci(p, ".webp") || ends_with_ci(p, ".svg") {
                water_xuanwu = water_xuanwu + 1
            } else {
                earth_qilin = earth_qilin + 1
            }
        }
        i = i + 1
    }

    let total_kb = total_bytes / 1024

    // Dominant Five-Element Guardian Beast, Chinese Martial Art & Immortal Cultivation Art
    var dominant_beast = "中央麒麟"
    var martial_art = "武当太极云手"
    var immortal_art = "紫府固元诀"
    var wuyin_advice = "中宫厚土稳固 · 宜配宫音安神"

    var max_v = earth_qilin
    if wood_qinglong > max_v {
        max_v = wood_qinglong
        dominant_beast = "东海青龙"
        martial_art = "少林易筋行气"
        immortal_art = "青莲御风剑诀"
        wuyin_advice = "青龙木气充盈 · 宜听角音舒畅"
    }
    if metal_baihu > max_v {
        max_v = metal_baihu
        dominant_beast = "西极白虎"
        martial_art = "咏春寸劲破风"
        immortal_art = "太虚周天剑阵"
        wuyin_advice = "白虎金锐当令 · 宜配商音清肃"
    }
    if water_xuanwu > max_v {
        max_v = water_xuanwu
        dominant_beast = "北冥玄武"
        martial_art = "八卦游身连环掌"
        immortal_art = "玄冥沧海归元诀"
        wuyin_advice = "玄武水象深湛 · 宜听羽音入静"
    }
    if fire_zhuque > max_v {
        max_v = fire_zhuque
        dominant_beast = "丹穴朱雀"
        martial_art = "形意五行炮拳"
        immortal_art = "南明丹鼎离火诀"
        wuyin_advice = "朱雀火韵炽盛 · 宜配徵音明心"
    }

    // Cultivation Realm (仙途修为境界) based on total files & KB
    var realm = "炼气初阶"
    var dantian_qi: i64 = 36
    if total_files >= 300 || total_kb >= 102400 {
        realm = "大乘飞升"
        dantian_qi = 99
    } else if total_files >= 200 || total_kb >= 20480 {
        realm = "渡劫真仙"
        dantian_qi = 95
    } else if total_files >= 120 || total_kb >= 5120 {
        realm = "化神圆满"
        dantian_qi = 90
    } else if total_files >= 60 || total_kb >= 1024 {
        realm = "元婴出窍"
        dantian_qi = 82
    } else if total_files >= 20 {
        realm = "金丹大道"
        dantian_qi = 72
    } else if total_files > 0 {
        realm = "筑基初成"
        dantian_qi = 58
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalKb\":$total_kb,\"woodQinglong\":$wood_qinglong,\"fireZhuque\":$fire_zhuque,\"earthQilin\":$earth_qilin,\"metalBaihu\":$metal_baihu,\"waterXuanwu\":$water_xuanwu,\"dominantBeast\":\"$dominant_beast\",\"martialArt\":\"$martial_art\",\"immortalArt\":\"$immortal_art\",\"cultivationRealm\":\"$realm\",\"dantianQi\":$dantian_qi,\"wuyinAdvice\":\"$wuyin_advice\",\"elapsedMs\":$elapsed}")
    0
}
