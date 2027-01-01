// grace/xuanji_grace_bagua_cast.grace — 璇玑 · Grace 0.3.8 《赛博玄枢·六十四卦》原生推演引擎 (42nd Grace ELF · Module #149)
// Capability firewall: pure computation (no network, no write)
// Usage: xuanji-grace-bagua-cast [seeded_cast|trigram_pair|manual_lines] <arg1> <arg2>

use std.sys
use std.time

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

fn tri_name(code: i64) -> str {
    if code == 7 { return "乾" }
    if code == 6 { return "兑" }
    if code == 5 { return "离" }
    if code == 4 { return "震" }
    if code == 3 { return "巽" }
    if code == 2 { return "坎" }
    if code == 1 { return "艮" }
    "坤"
}

fn tri_symbol(code: i64) -> str {
    if code == 7 { return "☰" }
    if code == 6 { return "☱" }
    if code == 5 { return "☲" }
    if code == 4 { return "☳" }
    if code == 3 { return "☴" }
    if code == 2 { return "☵" }
    if code == 1 { return "☶" }
    "☷"
}

fn tri_elem(code: i64) -> str {
    if code == 7 || code == 6 { return "金" }
    if code == 5 { return "火" }
    if code == 4 || code == 3 { return "木" }
    if code == 2 { return "水" }
    "土"
}

fn elem_idx(code: i64) -> i64 {
    // 0:木 1:火 2:土 3:金 4:水
    if code == 4 || code == 3 { return 0 }
    if code == 5 { return 1 }
    if code == 1 || code == 0 { return 2 }
    if code == 7 || code == 6 { return 3 }
    4
}

fn ti_yong_relation(ti_code: i64, yong_code: i64) -> str {
    let t = elem_idx(ti_code)
    let y = elem_idx(yong_code)
    if t == y { return "体用比和 · 顺势笃行" }
    if (y + 1) % 5 == t { return "用生体 · 贵人相助大吉" }
    if (t + 2) % 5 == y { return "体克用 · 主动破局小吉" }
    if (t + 1) % 5 == y { return "体生用 · 谨防精力耗散" }
    "用克体 · 守正待时宜慎"
}

fn hex_name(lo: i64, up: i64) -> str {
    let idx = up * 8 + lo
    // up=7 (乾上)
    if idx == 63 { return "乾为天" }
    if idx == 62 { return "天泽履" }
    if idx == 61 { return "天火同人" }
    if idx == 60 { return "天雷无妄" }
    if idx == 59 { return "天风姤" }
    if idx == 58 { return "天水讼" }
    if idx == 57 { return "天山遁" }
    if idx == 56 { return "天地否" }
    // up=6 (兑上)
    if idx == 55 { return "泽天夬" }
    if idx == 54 { return "兑为泽" }
    if idx == 53 { return "泽火革" }
    if idx == 52 { return "泽雷随" }
    if idx == 51 { return "泽风大过" }
    if idx == 50 { return "泽水困" }
    if idx == 49 { return "泽山咸" }
    if idx == 48 { return "泽地萃" }
    // up=5 (离上)
    if idx == 47 { return "火天大有" }
    if idx == 46 { return "火泽睽" }
    if idx == 45 { return "离为火" }
    if idx == 44 { return "火雷噬嗑" }
    if idx == 43 { return "火风鼎" }
    if idx == 42 { return "火水未济" }
    if idx == 41 { return "火山旅" }
    if idx == 40 { return "火地晋" }
    // up=4 (震上)
    if idx == 39 { return "雷天大壮" }
    if idx == 38 { return "雷泽归妹" }
    if idx == 37 { return "雷火丰" }
    if idx == 36 { return "震为雷" }
    if idx == 35 { return "雷风恒" }
    if idx == 34 { return "雷水解" }
    if idx == 33 { return "雷山小过" }
    if idx == 32 { return "雷地豫" }
    // up=3 (巽上)
    if idx == 31 { return "风天小畜" }
    if idx == 30 { return "风泽中孚" }
    if idx == 29 { return "风火家人" }
    if idx == 28 { return "风雷益" }
    if idx == 27 { return "巽为风" }
    if idx == 26 { return "风水涣" }
    if idx == 25 { return "风山渐" }
    if idx == 24 { return "风地观" }
    // up=2 (坎上)
    if idx == 23 { return "水天需" }
    if idx == 22 { return "水泽节" }
    if idx == 21 { return "水火既济" }
    if idx == 20 { return "水雷屯" }
    if idx == 19 { return "水风井" }
    if idx == 18 { return "坎为水" }
    if idx == 17 { return "水山蹇" }
    if idx == 16 { return "水地比" }
    // up=1 (艮上)
    if idx == 15 { return "山天大畜" }
    if idx == 14 { return "山泽损" }
    if idx == 13 { return "山火贲" }
    if idx == 12 { return "山雷颐" }
    if idx == 11 { return "山风蛊" }
    if idx == 10 { return "山水蒙" }
    if idx == 9 { return "艮为山" }
    if idx == 8 { return "山地剥" }
    // up=0 (坤上)
    if idx == 7 { return "地天泰" }
    if idx == 6 { return "地泽临" }
    if idx == 5 { return "地火明夷" }
    if idx == 4 { return "地雷复" }
    if idx == 3 { return "地风升" }
    if idx == 2 { return "地水师" }
    if idx == 1 { return "地山谦" }
    "坤为地"
}

fn hex_num(lo: i64, up: i64) -> i64 {
    let idx = up * 8 + lo
    if idx == 63 { return 1 }
    if idx == 0 { return 2 }
    if idx == 20 { return 3 }
    if idx == 10 { return 4 }
    if idx == 23 { return 5 }
    if idx == 58 { return 6 }
    if idx == 2 { return 7 }
    if idx == 16 { return 8 }
    if idx == 31 { return 9 }
    if idx == 62 { return 10 }
    if idx == 7 { return 11 }
    if idx == 56 { return 12 }
    if idx == 61 { return 13 }
    if idx == 47 { return 14 }
    if idx == 1 { return 15 }
    if idx == 32 { return 16 }
    if idx == 52 { return 17 }
    if idx == 11 { return 18 }
    if idx == 6 { return 19 }
    if idx == 24 { return 20 }
    if idx == 44 { return 21 }
    if idx == 13 { return 22 }
    if idx == 8 { return 23 }
    if idx == 4 { return 24 }
    if idx == 60 { return 25 }
    if idx == 15 { return 26 }
    if idx == 12 { return 27 }
    if idx == 51 { return 28 }
    if idx == 18 { return 29 }
    if idx == 45 { return 30 }
    if idx == 49 { return 31 }
    if idx == 35 { return 32 }
    if idx == 57 { return 33 }
    if idx == 39 { return 34 }
    if idx == 40 { return 35 }
    if idx == 5 { return 36 }
    if idx == 29 { return 37 }
    if idx == 46 { return 38 }
    if idx == 17 { return 39 }
    if idx == 34 { return 40 }
    if idx == 14 { return 41 }
    if idx == 28 { return 42 }
    if idx == 55 { return 43 }
    if idx == 59 { return 44 }
    if idx == 48 { return 45 }
    if idx == 3 { return 46 }
    if idx == 50 { return 47 }
    if idx == 19 { return 48 }
    if idx == 53 { return 49 }
    if idx == 43 { return 50 }
    if idx == 36 { return 51 }
    if idx == 9 { return 52 }
    if idx == 25 { return 53 }
    if idx == 38 { return 54 }
    if idx == 37 { return 55 }
    if idx == 41 { return 56 }
    if idx == 27 { return 57 }
    if idx == 54 { return 58 }
    if idx == 26 { return 59 }
    if idx == 22 { return 60 }
    if idx == 30 { return 61 }
    if idx == 33 { return 62 }
    if idx == 21 { return 63 }
    64
}

fn parse_bits3(s: str, fallback: i64) -> i64 {
    if s.len() < 3 { return fallback }
    let b0 = if s.byte_at(0) == 49 { 1 } else { 0 }
    let b1 = if s.byte_at(1) == 49 { 1 } else { 0 }
    let b2 = if s.byte_at(2) == 49 { 1 } else { 0 }
    // bits_bottom_to_top: index 0 is bottom (bit 0), index 1 is middle (bit 1), index 2 is top (bit 2)
    b0 + b1 * 2 + b2 * 4
}

fn parse_csv_line(s: str, target_idx: i64, fallback: i64) -> i64 {
    let n = s.len()
    var cur: i64 = 0
    var i: i64 = 0
    while i < n {
        let ch = s.byte_at(i)
        if ch >= 54 && ch <= 57 {
            if cur == target_idx {
                return ch - 48
            }
            cur = cur + 1
        }
        i = i + 1
    }
    fallback
}

fn main() -> i64 {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let mode = if argc > 1 { sys.arg(1) } else { "seeded_cast" }
    let arg1 = if argc > 2 { sys.arg(2) } else { "xuanji-prometheus-ember" }
    let arg2 = if argc > 3 { sys.arg(3) } else { "101" }

    var l1: i64 = 7
    var l2: i64 = 8
    var l3: i64 = 9
    var l4: i64 = 7
    var l5: i64 = 6
    var l6: i64 = 8

    if mode == "trigram_pair" {
        let lo = parse_bits3(arg1, 7)
        let up = parse_bits3(arg2, 5)
        l1 = if (lo % 2) == 1 { 7 } else { 8 }
        l2 = if ((lo / 2) % 2) == 1 { 7 } else { 8 }
        l3 = if ((lo / 4) % 2) == 1 { 7 } else { 8 }
        l4 = if (up % 2) == 1 { 7 } else { 8 }
        l5 = if ((up / 2) % 2) == 1 { 7 } else { 8 }
        l6 = if ((up / 4) % 2) == 1 { 7 } else { 8 }
    } else if mode == "manual_lines" {
        l1 = parse_csv_line(arg1, 0, 7)
        l2 = parse_csv_line(arg1, 1, 8)
        l3 = parse_csv_line(arg1, 2, 9)
        l4 = parse_csv_line(arg1, 3, 7)
        l5 = parse_csv_line(arg1, 4, 6)
        l6 = parse_csv_line(arg1, 5, 8)
    } else {
        // seeded_cast: deterministic hash -> three-coin distribution (6,7,8,9)
        var h: i64 = 1469598103
        let sn = arg1.len()
        var i: i64 = 0
        while i < sn {
            h = (h * 131 + arg1.byte_at(i) + i * 17) % 2147483647
            i = i + 1
        }
        let m1 = (h + 13) % 8
        let m2 = (h / 7 + 29) % 8
        let m3 = (h / 31 + 47) % 8
        let m4 = (h / 127 + 61) % 8
        let m5 = (h / 509 + 73) % 8
        let m6 = (h / 2039 + 89) % 8
        l1 = if m1 == 0 { 6 } else if m1 <= 3 { 7 } else if m1 <= 6 { 8 } else { 9 }
        l2 = if m2 == 0 { 6 } else if m2 <= 3 { 7 } else if m2 <= 6 { 8 } else { 9 }
        l3 = if m3 == 0 { 6 } else if m3 <= 3 { 7 } else if m3 <= 6 { 8 } else { 9 }
        l4 = if m4 == 0 { 6 } else if m4 <= 3 { 7 } else if m4 <= 6 { 8 } else { 9 }
        l5 = if m5 == 0 { 6 } else if m5 <= 3 { 7 } else if m5 <= 6 { 8 } else { 9 }
        l6 = if m6 == 0 { 6 } else if m6 <= 3 { 7 } else if m6 <= 6 { 8 } else { 9 }
    }

    let b1 = if l1 == 7 || l1 == 9 { 1 } else { 0 }
    let b2 = if l2 == 7 || l2 == 9 { 1 } else { 0 }
    let b3 = if l3 == 7 || l3 == 9 { 1 } else { 0 }
    let b4 = if l4 == 7 || l4 == 9 { 1 } else { 0 }
    let b5 = if l5 == 7 || l5 == 9 { 1 } else { 0 }
    let b6 = if l6 == 7 || l6 == 9 { 1 } else { 0 }

    let r1 = if l1 == 9 { 0 } else if l1 == 6 { 1 } else { b1 }
    let r2 = if l2 == 9 { 0 } else if l2 == 6 { 1 } else { b2 }
    let r3 = if l3 == 9 { 0 } else if l3 == 6 { 1 } else { b3 }
    let r4 = if l4 == 9 { 0 } else if l4 == 6 { 1 } else { b4 }
    let r5 = if l5 == 9 { 0 } else if l5 == 6 { 1 } else { b5 }
    let r6 = if l6 == 9 { 0 } else if l6 == 6 { 1 } else { b6 }

    let p_lo = b1 + b2 * 2 + b3 * 4
    let p_up = b4 + b5 * 2 + b6 * 4
    let r_lo = r1 + r2 * 2 + r3 * 4
    let r_up = r4 + r5 * 2 + r6 * 4
    let n_lo = b2 + b3 * 2 + b4 * 4
    let n_up = b3 + b4 * 2 + b5 * 4
    let o_lo = (1 - b1) + (1 - b2) * 2 + (1 - b3) * 4
    let o_up = (1 - b4) + (1 - b5) * 2 + (1 - b6) * 4
    let i_lo = b6 + b5 * 2 + b4 * 4
    let i_up = b3 + b2 * 2 + b1 * 4

    let p_num = hex_num(p_lo, p_up)
    let p_name = hex_name(p_lo, p_up)
    let r_num = hex_num(r_lo, r_up)
    let r_name = hex_name(r_lo, r_up)
    let n_name = hex_name(n_lo, n_up)
    let o_name = hex_name(o_lo, o_up)
    let i_name = hex_name(i_lo, i_up)

    var moving = ""
    var move_count: i64 = 0
    if l1 == 6 || l1 == 9 { moving = "1"; move_count = move_count + 1 }
    if l2 == 6 || l2 == 9 { moving = if move_count > 0 { "$moving,2" } else { "2" }; move_count = move_count + 1 }
    if l3 == 6 || l3 == 9 { moving = if move_count > 0 { "$moving,3" } else { "3" }; move_count = move_count + 1 }
    if l4 == 6 || l4 == 9 { moving = if move_count > 0 { "$moving,4" } else { "4" }; move_count = move_count + 1 }
    if l5 == 6 || l5 == 9 { moving = if move_count > 0 { "$moving,5" } else { "5" }; move_count = move_count + 1 }
    if l6 == 6 || l6 == 9 { moving = if move_count > 0 { "$moving,6" } else { "6" }; move_count = move_count + 1 }

    let lo_name = tri_name(p_lo)
    let lo_sym = tri_symbol(p_lo)
    let lo_el = tri_elem(p_lo)
    let up_name = tri_name(p_up)
    let up_sym = tri_symbol(p_up)
    let up_el = tri_elem(p_up)
    let ti_yong = ti_yong_relation(p_lo, p_up)

    let elapsed = time.unix_ms() - t0
    let mode_esc = json_escape(mode)
    let arg1_esc = json_escape(arg1)
    println("{\"engine\":\"grace-0.3.8\",\"mode\":\"$mode_esc\",\"input\":\"$arg1_esc\",\"lines\":[$l1,$l2,$l3,$l4,$l5,$l6],\"movingLines\":\"$moving\",\"movingCount\":$move_count,\"primaryNumber\":$p_num,\"primaryName\":\"$p_name\",\"lowerTrigram\":\"$lo_name\",\"lowerSymbol\":\"$lo_sym\",\"lowerElement\":\"$lo_el\",\"upperTrigram\":\"$up_name\",\"upperSymbol\":\"$up_sym\",\"upperElement\":\"$up_el\",\"relatingNumber\":$r_num,\"relatingName\":\"$r_name\",\"nuclearName\":\"$n_name\",\"oppositeName\":\"$o_name\",\"inverseName\":\"$i_name\",\"tiYongVerdict\":\"$ti_yong\",\"elapsedMs\":$elapsed}")
    0
}
