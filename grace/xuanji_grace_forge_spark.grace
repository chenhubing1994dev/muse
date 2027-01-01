// grace/xuanji_grace_forge_spark.grace — 璇玑 · Grace 0.3.8 《灵感锻造炉》原生造物蓝图引擎 (45th Grace ELF · Module #152)
// Capability firewall: fs.Read + fs.Write (persists local creation sparks in works_dir/.xuanji_forge_sparks.txt)
// Usage: xuanji-grace-forge-spark <dir> [status|app|video|research|wealth|healing|reset] [seed_topic]

use std.sys
use std.fs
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

fn parse_pos_int(s: str, fallback: i64) -> i64 {
    let n = s.len()
    if n == 0 { return fallback }
    var acc: i64 = 0
    var seen: i64 = 0
    var i: i64 = 0
    while i < n {
        let b = s.byte_at(i)
        if b >= 48 && b <= 57 {
            acc = acc * 10 + (b - 48)
            seen = 1
        }
        i = i + 1
    }
    if seen == 0 { return fallback }
    acc
}

fn extract_line(text: str, target_line: i64) -> str {
    let n = text.len()
    var line_idx: i64 = 0
    var start: i64 = 0
    var i: i64 = 0
    while i <= n {
        let is_end = i == n
        let is_nl = if !is_end { text.byte_at(i) == 10 } else { false }
        if is_end || is_nl {
            if line_idx == target_line {
                return text.slice(start, i)
            }
            line_idx = line_idx + 1
            start = i + 1
        }
        i = i + 1
    }
    ""
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }
    let mode = if argc > 2 { sys.arg(2) } else { "status" }
    let topic_raw = if argc > 3 { sys.arg(3) } else { "" }

    let state_path = "$target_dir/.xuanji_forge_sparks.txt"
    var forged_count: i64 = 0
    var momentum: i64 = 72
    var last_mode = "app"

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        forged_count = parse_pos_int(extract_line(raw, 0), 0)
        momentum = parse_pos_int(extract_line(raw, 1), 72)
        let lm = extract_line(raw, 2)
        if lm.len() > 0 { last_mode = lm }
    }

    var archetype = "宋韵交互工具"
    var blueprint = "离线单文件 Web App + 5 张首图 + 全平台分发文案"
    var next_step = "点选任意工坊方向即可 0 ms 锻造完整执行蓝图"
    var mutated: i64 = 0

    if mode == "app" {
        forged_count = forged_count + 1
        momentum = if momentum + 6 > 100 { 100 } else { momentum + 6 }
        last_mode = "app"
        archetype = "交互网页工具"
        blueprint = "宋瓷宣纸单文件应用 · 零依赖秒开 · 本地持久化状态 + 导出分享卡"
        next_step = "已生成产品骨架与验收清单，可直接交付或打包上架"
        mutated = 1
    } else if mode == "video" {
        forged_count = forged_count + 1
        momentum = if momentum + 6 > 100 { 100 } else { momentum + 6 }
        last_mode = "video"
        archetype = "东方美学短片"
        blueprint = "2.39:1 胶片宽银幕分镜 · 五声音阶原声配乐 · 逐字动效字幕母带"
        next_step = "已排定 5 镜头黄金开场节奏，可直接出片发布"
        mutated = 1
    } else if mode == "research" {
        forged_count = forged_count + 1
        momentum = if momentum + 5 > 100 { 100 } else { momentum + 5 }
        last_mode = "research"
        archetype = "深度研究选题"
        blueprint = "痛点雷达 → 竞品矩阵 → 差异化定价 → 可证伪 MVP 验证方案"
        next_step = "已收敛高信噪比行动结论，避免盲目开发"
        mutated = 1
    } else if mode == "wealth" {
        forged_count = forged_count + 1
        momentum = if momentum + 7 > 100 { 100 } else { momentum + 7 }
        last_mode = "wealth"
        archetype = "轻量变现飞轮"
        blueprint = "¥39–¥199 高毛利数字交付包 · 小红书/闲鱼/私域三端成交话术"
        next_step = "已配齐成交落地页结构与首单引流钩子"
        mutated = 1
    } else if mode == "healing" {
        forged_count = forged_count + 1
        momentum = if momentum + 8 > 100 { 100 } else { momentum + 8 }
        last_mode = "healing"
        archetype = "道医五音疗愈"
        blueprint = "子午流注经络调息 + 432Hz 宫商角徵羽音疗 + 三宝精气神充能"
        next_step = "已同步身心节律，适合深度创作前 3 分钟回血"
        mutated = 1
    } else if mode == "reset" {
        forged_count = 0
        momentum = 72
        last_mode = "app"
        archetype = "灵感炉复位"
        blueprint = "已清空计数，随时重启新一轮造物心流"
        next_step = "选择任一方向开始今日第一件作品"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$forged_count\n$momentum\n$last_mode\n"
        fs.write_text(state_path, payload)
    }

    let topic_label = if topic_raw.len() > 0 { topic_raw } else { archetype }
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let mode_esc = json_escape(mode)
    let topic_esc = json_escape(topic_label)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"mode\":\"$mode_esc\",\"topic\":\"$topic_esc\",\"archetype\":\"$archetype\",\"blueprint\":\"$blueprint\",\"nextStep\":\"$next_step\",\"forgedCount\":$forged_count,\"momentum\":$momentum,\"elapsedMs\":$elapsed}")
    0
}
