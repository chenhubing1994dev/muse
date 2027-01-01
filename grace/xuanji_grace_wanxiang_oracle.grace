// grace/xuanji_grace_wanxiang_oracle.grace — 璇玑 · Grace 0.3.8 《万象归元》玄学九脉合参原生引擎 (41st Grace ELF · Module #148)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-wanxiang-oracle <dir> [career|wealth|health|study|love|travel]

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

fn walk_count(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_count(full, mut files)
            } else {
                files.push(name)
            }
        }
        i = i + 1
    }
}

fn shichen_name(idx: i64) -> str {
    if idx == 0 { return "子时·足少阳胆经" }
    if idx == 1 { return "丑时·足厥阴肝经" }
    if idx == 2 { return "寅时·手太阴肺经" }
    if idx == 3 { return "卯时·手阳明大肠经" }
    if idx == 4 { return "辰时·足阳明胃经" }
    if idx == 5 { return "巳时·足太阴脾经" }
    if idx == 6 { return "午时·手少阴心经" }
    if idx == 7 { return "未时·手太阳小肠经" }
    if idx == 8 { return "申时·足太阳膀胱经" }
    if idx == 9 { return "酉时·足少阴肾经" }
    if idx == 10 { return "戌时·手厥阴心包经" }
    "亥时·手少阳三焦经"
}

fn hexagram_name(idx: i64) -> str {
    let m = idx % 8
    if m == 0 { return "地天泰 → 火天大有（用生体·大吉）" }
    if m == 1 { return "水火既济 → 泽火革（阴阳交泰·吉）" }
    if m == 2 { return "乾为天 → 风天小畜（刚健有为·吉）" }
    if m == 3 { return "风雷益 → 水雷屯（损上益下·利进）" }
    if m == 4 { return "火风鼎 → 山风蛊（革故鼎新·吉）" }
    if m == 5 { return "地山谦 → 雷山小过（谦尊而光·稳吉）" }
    if m == 6 { return "泽山咸 → 水山蹇（感应和合·吉）" }
    "雷地豫 → 坤为地（顺势而动·和鸣）"
}

fn liuren_keti(idx: i64) -> str {
    let m = idx % 6
    if m == 0 { return "贼克课·初传青龙发用" }
    if m == 1 { return "比用课·贵人临门" }
    if m == 2 { return "涉害课·六合相生" }
    if m == 3 { return "遥克课·太常纳福" }
    if m == 4 { return "昴星课·太阴护持" }
    "别责课·天后归元"
}

fn huangli_name(idx: i64) -> str {
    let m = idx % 6
    if m == 0 { return "成日·青龙黄道（宜开市签约）" }
    if m == 1 { return "开日·明堂黄道（宜启学出行）" }
    if m == 2 { return "定日·金匮黄道（宜立契安顿）" }
    if m == 3 { return "除日·天德黄道（宜扫舍养生）" }
    if m == 4 { return "收日·玉堂黄道（宜纳财归仓）" }
    "满日·司命黄道（宜祈福会友）"
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }
    let intent = if argc > 2 { sys.arg(2) } else { "career" }

    var files = StrVec.new()
    walk_count(target_dir, mut files)
    let total = files.len()

    let unix_sec = t0 / 1000
    let day_num = unix_sec / 86400
    let hour_utc = (unix_sec / 3600) % 24
    let hour_cn = (hour_utc + 8) % 24
    let sc_idx = ((hour_cn + 1) % 24) / 2

    var intent_label = "事业功名"
    var intent_seed: i64 = 1
    var qimen_gate = "开门"
    if intent == "wealth" {
        intent_label = "求财纳禄"
        intent_seed = 2
        qimen_gate = "生门"
    } else if intent == "health" {
        intent_label = "道医养生"
        intent_seed = 3
        qimen_gate = "休门"
    } else if intent == "study" {
        intent_label = "学业文昌"
        intent_seed = 4
        qimen_gate = "景门"
    } else if intent == "love" {
        intent_label = "姻缘人合"
        intent_seed = 5
        qimen_gate = "六合休门"
    } else if intent == "travel" {
        intent_label = "出行远游"
        intent_seed = 6
        qimen_gate = "开门驿马"
    }

    let ju_num = ((day_num + sc_idx + intent_seed) % 9) + 1
    let qimen_ju = "阳遁$ju_num局 · $qimen_gate得使"
    let shichen = shichen_name(sc_idx)
    let keti = liuren_keti(day_num + intent_seed)
    let hex = hexagram_name(day_num + sc_idx + intent_seed)
    let hl = huangli_name(day_num + intent_seed)

    let ji_cnt = 6 + ((day_num + intent_seed + total) % 3)
    let shen_cnt = if ji_cnt >= 8 { 0 } else { 1 }
    let ping_cnt = 9 - ji_cnt - shen_cnt
    let grand_score = 84 + ji_cnt * 2

    var verdict = "九脉同频共振，问「$intent_label」天时地利俱协，宜乘势笃行"
    if ji_cnt <= 6 {
        verdict = "九脉动静相宜，问「$intent_label」宜顺势稳进、配五音调气"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let int_esc = json_escape(intent)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"intent\":\"$int_esc\",\"intentLabel\":\"$intent_label\",\"totalFiles\":$total,\"shichen\":\"$shichen\",\"qimenJu\":\"$qimen_ju\",\"liurenKeti\":\"$keti\",\"hexagram\":\"$hex\",\"huangli\":\"$hl\",\"jiCount\":$ji_cnt,\"pingCount\":$ping_cnt,\"shenCount\":$shen_cnt,\"grandScore\":$grand_score,\"verdict\":\"$verdict\",\"elapsedMs\":$elapsed}")
    0
}
