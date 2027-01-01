// grace/xuanji_grace_task_triage.grace — 璇玑 · Grace 0.3.8 《任务心流分诊》原生执行账本引擎 (47th Grace ELF · Module #154)
// Capability firewall: fs.Read + fs.Write (persists local task triage ledger in works_dir/.xuanji_task_triage.txt)
// Usage: xuanji-grace-task-triage <dir> [status|focus|complete|sprint|defer|reset]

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

fn clamp_i64(v: i64, lo: i64, hi: i64) -> i64 {
    if v < lo { return lo }
    if v > hi { return hi }
    v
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
    let action = if argc > 2 { sys.arg(2) } else { "status" }

    let state_path = "$target_dir/.xuanji_task_triage.txt"
    var completed_count: i64 = 0
    var sprint_count: i64 = 0
    var focus_score: i64 = 75
    var deferred_count: i64 = 0

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        completed_count = parse_pos_int(extract_line(raw, 0), 0)
        sprint_count = parse_pos_int(extract_line(raw, 1), 0)
        focus_score = clamp_i64(parse_pos_int(extract_line(raw, 2), 75), 0, 100)
        deferred_count = parse_pos_int(extract_line(raw, 3), 0)
    }

    var priority_task = "聚焦当前最高杠杆成品，先闭环一件最小可交付物"
    var advice = "任务分诊已同步，可随时排定首务、打卡完结或开启 25 分钟心流冲刺"
    var mutated: i64 = 0

    if action == "focus" {
        focus_score = clamp_i64(focus_score + 8, 0, 100)
        priority_task = "P0 首务：完成当前核心功能实测并打包交付"
        advice = "已锁定单一最高优先级目标，屏蔽支线干扰（专注度+8）"
        mutated = 1
    } else if action == "complete" {
        completed_count = completed_count + 1
        focus_score = clamp_i64(focus_score + 6, 0, 100)
        priority_task = "已达成 $completed_count 项闭环成果，乘胜推进下一关键节点"
        advice = "打卡完结 +1！真实交付正向反馈已记入本地心流账本"
        mutated = 1
    } else if action == "sprint" {
        sprint_count = sprint_count + 1
        focus_score = clamp_i64(focus_score + 10, 0, 100)
        priority_task = "第 $sprint_count 轮 25 分钟无干扰深度冲刺进行中"
        advice = "心流冲刺启动：关闭多余页签，一口气跑通核心闭环（专注度+10）"
        mutated = 1
    } else if action == "defer" {
        deferred_count = deferred_count + 1
        focus_score = clamp_i64(focus_score + 3, 0, 100)
        priority_task = "已将低优先级支线延后复盘，轻装上阵"
        advice = "温和延期减负 +1，把精力留给最值得做的 20% 核心事项"
        mutated = 1
    } else if action == "reset" {
        completed_count = 0
        sprint_count = 0
        focus_score = 75
        deferred_count = 0
        priority_task = "今日任务队列已清零，重新开启轻盈节奏"
        advice = "任务心流计数已重置"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$completed_count\n$sprint_count\n$focus_score\n$deferred_count\n"
        fs.write_text(state_path, payload)
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let act_esc = json_escape(action)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"action\":\"$act_esc\",\"completedCount\":$completed_count,\"sprintCount\":$sprint_count,\"deferredCount\":$deferred_count,\"focusScore\":$focus_score,\"priorityTask\":\"$priority_task\",\"triageAdvice\":\"$advice\",\"elapsedMs\":$elapsed}")
    0
}
