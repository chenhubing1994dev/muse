// grace/xuanji_grace_shanhai.grace — 璇玑 · Grace 0.3.8 《山海经》护匣上古神兽定象与灵脉巡检原生引擎 (32nd Grace ELF · Module #111)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-shanhai <dir>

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
    var media_count: i64 = 0
    var code_count: i64 = 0
    var doc_count: i64 = 0
    var heavy_count: i64 = 0

    var i: i64 = 0
    while i < nf {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz >= 1048576 {
                heavy_count = heavy_count + 1
            }
            if ends_with_ci(p, ".png") || ends_with_ci(p, ".jpg") || ends_with_ci(p, ".jpeg") || ends_with_ci(p, ".webp") || ends_with_ci(p, ".mp4") || ends_with_ci(p, ".wav") || ends_with_ci(p, ".mp3") {
                media_count = media_count + 1
            } else if ends_with_ci(p, ".rs") || ends_with_ci(p, ".ts") || ends_with_ci(p, ".js") || ends_with_ci(p, ".svelte") || ends_with_ci(p, ".py") || ends_with_ci(p, ".grace") || ends_with_ci(p, ".ichor") || ends_with_ci(p, ".wasm") {
                code_count = code_count + 1
            } else if ends_with_ci(p, ".md") || ends_with_ci(p, ".txt") || ends_with_ci(p, ".json") || ends_with_ci(p, ".html") || ends_with_ci(p, ".pdf") {
                doc_count = doc_count + 1
            }
        }
        i = i + 1
    }

    let total_kb = total_bytes / 1024

    // Deterministic Shanhaijing Guardian Beast mapping based on real workspace profile
    var beast_name = "大荒应龙"
    var beast_title = "玄玑初开 · 蓄势腾云"
    var beast_realm = "大荒东经 · 南极"
    var classic_excerpt = "应龙处南极，蓄水兴云，万象初成。"
    var element = "木水"
    var auspicious_score: i64 = 90

    if heavy_count >= 5 || total_kb >= 51200 {
        beast_name = "北冥鲲鹏"
        beast_title = "巨匣吞吐 · 扶摇九万"
        beast_realm = "大荒北经 · 北冥"
        classic_excerpt = "北冥有鱼化而为鹏，翼若垂天之云，重仓万象。"
        element = "水金"
        auspicious_score = 98
    } else if code_count >= media_count && code_count >= 20 {
        beast_name = "钟山烛龙"
        beast_title = "昼夜常新 · 码源炽盛"
        beast_realm = "大荒北经 · 钟山"
        classic_excerpt = "视为昼，瞑为夜，吹为冬，呼为夏，衔烛照九阴。"
        element = "火金"
        auspicious_score = 97
    } else if media_count >= 12 && media_count >= doc_count {
        beast_name = "丹穴凤凰"
        beast_title = "五采影音 · 自歌自舞"
        beast_realm = "南山经 · 丹穴山"
        classic_excerpt = "丹穴之山有鸟焉，五采而文，饮食自然，自歌自舞。"
        element = "火木"
        auspicious_score = 96
    } else if total_files >= 50 {
        beast_name = "青丘九尾狐"
        beast_title = "灵动轻卷 · 丰盈多维"
        beast_realm = "南山经 · 青丘山"
        classic_excerpt = "青丘之山有兽焉，其状如狐而九尾，佩之不蛊。"
        element = "木火"
        auspicious_score = 95
    } else if total_files > 0 {
        beast_name = "昆仑白泽"
        beast_title = "百器通晓 · 典籍清朗"
        beast_realm = "西山经 · 昆仑丘"
        classic_excerpt = "白泽能言，通万物之情，晓天下鬼神百器之事。"
        element = "金土"
        auspicious_score = 94
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalKb\":$total_kb,\"mediaCount\":$media_count,\"codeCount\":$code_count,\"docCount\":$doc_count,\"beastName\":\"$beast_name\",\"beastTitle\":\"$beast_title\",\"beastRealm\":\"$beast_realm\",\"classicExcerpt\":\"$classic_excerpt\",\"element\":\"$element\",\"auspiciousScore\":$auspicious_score,\"elapsedMs\":$elapsed}")
    0
}
