// grace/xuanji_grace_checksum.grace — 璇玑 · Grace 0.3.8 作品匣 FNV-1a 64-bit 瞬时卷宗指纹原生引擎 (24th Grace ELF · 96模块)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-checksum <dir>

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

fn hex_nibble(v: i64) -> str {
    let d = v & 15
    let table = "0123456789ABCDEF"
    table.slice(d, d + 1)
}

fn u64_to_hex(h: i64) -> str {
    var out = ""
    var shift: i64 = 60
    while shift >= 0 {
        let nib = (h >> shift) & 15
        let ch = hex_nibble(nib)
        out = "$out$ch"
        shift = shift - 4
    }
    out
}

fn fnv_mix(h: i64, b: i64) -> i64 {
    let x = h ^ (b & 255)
    x * 1099511628211
}

fn walk_files(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    let n = entries.len()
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

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var sampled_bytes: i64 = 0
    // FNV-1a 64-bit offset basis (signed representation of 0xcbf29ce484222325)
    var hash: i64 = -3750763034362895579

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            // Mix path bytes
            let plen = p.len()
            var k: i64 = 0
            while k < plen {
                hash = fnv_mix(hash, p.byte_at(k))
                k = k + 1
            }
            // Mix file size bytes
            hash = fnv_mix(hash, sz & 255)
            hash = fnv_mix(hash, (sz >> 8) & 255)
            hash = fnv_mix(hash, (sz >> 16) & 255)
            hash = fnv_mix(hash, (sz >> 24) & 255)

            // Mix leading sample bytes (up to 64 bytes per file)
            if sz > 0 {
                let raw = fs.read_text(p)
                let rlen = raw.len()
                var lim = rlen
                if lim > 64 { lim = 64 }
                var j: i64 = 0
                while j < lim {
                    hash = fnv_mix(hash, raw.byte_at(j))
                    j = j + 1
                }
                sampled_bytes = sampled_bytes + lim
            }
        }
        i = i + 1
    }

    let tag = u64_to_hex(hash)
    var drift_status = "稳态"
    if total_files == 0 {
        drift_status = "空匣"
    }
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"sampledBytes\":$sampled_bytes,\"vaultTag\":\"$tag\",\"driftStatus\":\"$drift_status\",\"elapsedMs\":$elapsed}")
    0
}
