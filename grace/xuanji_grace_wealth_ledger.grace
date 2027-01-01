// grace/xuanji_grace_wealth_ledger.grace — 璇玑 · Grace 0.3.8 《聚宝账本》本地成交与利润引擎 (44th Grace ELF · Module #151)
// Capability firewall: fs.Read + fs.Write (persists local wealth ledger in works_dir/.xuanji_wealth_ledger.txt)
// Usage: xuanji-grace-wealth-ledger <dir> [status|sale|cost|reset] [amount]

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
    let action = if argc > 2 { sys.arg(2) } else { "status" }
    let amount_arg = if argc > 3 { parse_pos_int(sys.arg(3), 99) } else { 99 }

    let state_path = "$target_dir/.xuanji_wealth_ledger.txt"
    var total_rev: i64 = 0
    var total_cost: i64 = 0
    var order_count: i64 = 0
    var streak: i64 = 0

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        total_rev = parse_pos_int(extract_line(raw, 0), 0)
        total_cost = parse_pos_int(extract_line(raw, 1), 0)
        order_count = parse_pos_int(extract_line(raw, 2), 0)
        streak = parse_pos_int(extract_line(raw, 3), 0)
    }

    var note = "聚宝账本已同步，随时可记一笔实收或核算净利"
    var mutated: i64 = 0

    if action == "sale" {
        let amt = if amount_arg > 0 { amount_arg } else { 39 }
        total_rev = total_rev + amt
        order_count = order_count + 1
        streak = streak + 1
        note = "实收入账 ¥$amt（累计 $order_count 单 · 净利实时更新）"
        mutated = 1
    } else if action == "cost" {
        let amt = if amount_arg > 0 { amount_arg } else { 50 }
        total_cost = total_cost + amt
        note = "成本登记 ¥$amt（已自动扣减核算净利率）"
        mutated = 1
    } else if action == "reset" {
        total_rev = 0
        total_cost = 0
        order_count = 0
        streak = 0
        note = "聚宝账本已归零重算"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$total_rev\n$total_cost\n$order_count\n$streak\n"
        fs.write_text(state_path, payload)
    }

    let net_profit = total_rev - total_cost
    let avg_ticket = if order_count > 0 { total_rev / order_count } else { 0 }
    let margin_pct = if total_rev > 0 {
        let m = (net_profit * 100) / total_rev
        if m < 0 { 0 } else if m > 100 { 100 } else { m }
    } else { 100 }

    var grade = "蓄势开单 · 静待首捷"
    if net_profit >= 5000 {
        grade = "金玉满堂 · 飞轮高转"
    } else if net_profit >= 1000 {
        grade = "财源广进 · 稳步复利"
    } else if net_profit > 0 {
        grade = "首单告捷 · 现金流转正"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let act_esc = json_escape(action)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"action\":\"$act_esc\",\"totalRevenue\":$total_rev,\"totalCost\":$total_cost,\"netProfit\":$net_profit,\"orderCount\":$order_count,\"avgTicket\":$avg_ticket,\"marginPct\":$margin_pct,\"streak\":$streak,\"wealthGrade\":\"$grade\",\"actionNote\":\"$note\",\"elapsedMs\":$elapsed}")
    0
}
