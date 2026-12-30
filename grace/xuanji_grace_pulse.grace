// grace/xuanji_grace_pulse.grace — 璇玑 · Grace 0.3.8 零依赖原生算力脉象探针
// Explicit capability firewall: only fs.Read (pure everywhere else, zero writes, zero network)

use std.sys
use std.fs
use std.time
use std.str

fn parse_first_int(s: str) -> i64 {
    let n = s.len()
    var i: i64 = 0
    var started = false
    var acc: i64 = 0
    while i < n {
        let ch = s.byte_at(i)
        if ch >= 48 && ch <= 57 {
            started = true
            acc = acc * 10 + (ch - 48)
        } else if started {
            return acc
        }
        i = i + 1
    }
    acc
}

fn first_token(s: str) -> str {
    let n = s.len()
    var i: i64 = 0
    while i < n && (s.byte_at(i) == 32 || s.byte_at(i) == 9 || s.byte_at(i) == 10 || s.byte_at(i) == 13) {
        i = i + 1
    }
    var j = i
    while j < n && s.byte_at(j) != 32 && s.byte_at(j) != 9 && s.byte_at(j) != 10 && s.byte_at(j) != 13 {
        j = j + 1
    }
    if j > i { s.slice(i, j) } else { "0.00" }
}

fn trim_nl(s: str) -> str {
    var end = s.len()
    while end > 0 && (s.byte_at(end - 1) == 10 || s.byte_at(end - 1) == 13 || s.byte_at(end - 1) == 32) {
        end = end - 1
    }
    s.slice(0, end)
}

fn scan_dir_stats(dir: str) -> (i64, i64) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) {
        return (0, 0)
    }
    let entries = fs.list_dir(dir)
    var count: i64 = 0
    var total_bytes: i64 = 0
    var i: i64 = 0
    let n = entries.len()
    while i < n {
        let name = entries.get(i)
        let full = "$dir/$name"
        if fs.is_dir(full) {
            let sub = scan_dir_stats(full)
            count = count + sub.0
            total_bytes = total_bytes + sub.1
        } else {
            count = count + 1
            let sz = fs.file_size(full)
            if sz > 0 { total_bytes = total_bytes + sz }
        }
        i = i + 1
    }
    (count, total_bytes)
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let data_root = if sys.argc() > 1 { sys.arg(1) } else { "." }

    var hostname = "cachyos"
    if fs.exists("/etc/hostname") {
        let raw_h = trim_nl(fs.read_text("/etc/hostname"))
        if raw_h.len() > 0 { hostname = raw_h }
    }

    var mem_total_kb: i64 = 0
    var mem_avail_kb: i64 = 0
    if fs.exists("/proc/meminfo") {
        let meminfo = fs.read_text("/proc/meminfo")
        let lines = str.split(meminfo, "\n")
        var i: i64 = 0
        while i < lines.len() {
            let line = lines.get(i)
            if str.starts_with(line, "MemTotal:") {
                mem_total_kb = parse_first_int(line)
            } else if str.starts_with(line, "MemAvailable:") {
                mem_avail_kb = parse_first_int(line)
            }
            i = i + 1
        }
    }

    let ram_total_mb = mem_total_kb / 1024
    let ram_avail_mb = mem_avail_kb / 1024
    let ram_used_pct = if ram_total_mb > 0 { ((ram_total_mb - ram_avail_mb) * 100) / ram_total_mb } else { 0 }

    var load_1m = "0.00"
    if fs.exists("/proc/loadavg") {
        load_1m = first_token(fs.read_text("/proc/loadavg"))
    }

    var uptime_sec: i64 = 0
    if fs.exists("/proc/uptime") {
        uptime_sec = parse_first_int(fs.read_text("/proc/uptime"))
    }

    let works = scan_dir_stats("$data_root/outputs")
    let cache = scan_dir_stats("$data_root/cache")

    let elapsed = time.unix_ms() - t0
    println("{\"engine\":\"grace-0.3.8-native-elf\",\"hostname\":\"$hostname\",\"ram_total_mb\":$ram_total_mb,\"ram_avail_mb\":$ram_avail_mb,\"ram_used_pct\":$ram_used_pct,\"load_1m\":\"$load_1m\",\"uptime_sec\":$uptime_sec,\"works_count\":${works.0},\"works_bytes\":${works.1},\"cache_bytes\":${cache.1},\"elapsed_ms\":$elapsed}")
    0
}
