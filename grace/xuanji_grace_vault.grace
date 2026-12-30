// grace/xuanji_grace_vault.grace — 璇玑 · Grace 0.3.8 硬件 SHA-NI 作品匣指纹校验与防重引擎
// Capability firewall: strictly fs.Read only (pure crypto + zero disk writes)

use std.sys
use std.fs
use std.crypto
use std.time
use std.str
use std.collections

fn collect_files(dir: str, mut out: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) {
        return
    }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    let n = entries.len()
    while i < n {
        let name = entries.get(i)
        let full = "$dir/$name"
        if fs.is_dir(full) {
            collect_files(full, mut out)
        } else {
            out.push(full)
        }
        i = i + 1
    }
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let target_dir = if sys.argc() > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    var seen = StrVec.new()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var duplicate_files: i64 = 0
    var reclaimable_bytes: i64 = 0
    var merkle_seed = ""

    var i: i64 = 0
    let n = files.len()
    while i < n {
        let path = files.get(i)
        let sz = fs.file_size(path)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            let raw = fs.read_bytes(path)
            let digest = crypto.sha256_bytes(raw)
            // Check duplicate hash
            var dup = false
            var j: i64 = 0
            let sn = seen.len()
            while j < sn {
                if seen.get(j) == digest {
                    dup = true
                    break
                }
                j = j + 1
            }
            if dup {
                duplicate_files = duplicate_files + 1
                reclaimable_bytes = reclaimable_bytes + sz
            } else {
                seen.push(digest)
                if merkle_seed.len() < 4096 {
                    merkle_seed = "$merkle_seed$digest"
                }
            }
        }
        i = i + 1
    }

    let unique_hashes = seen.len()
    let vault_fp = crypto.sha256_str(merkle_seed).slice(0, 16)
    let elapsed = time.unix_ms() - t0

    println("{\"engine\":\"grace-0.3.8-sha-ni\",\"total_files\":$total_files,\"total_bytes\":$total_bytes,\"unique_hashes\":$unique_hashes,\"duplicate_files\":$duplicate_files,\"reclaimable_bytes\":$reclaimable_bytes,\"vault_fingerprint\":\"$vault_fp\",\"elapsed_ms\":$elapsed}")
    0
}
