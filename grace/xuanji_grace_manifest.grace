// grace/xuanji_grace_manifest.grace — 璇玑 · Grace 0.3.8 资产清单与硬件 Base64/SHA-NI 签名证明引擎
// Capability firewall: strictly fs.Read only (zero disk writes)

use std.sys
use std.fs
use std.crypto
use std.hash
use std.enc
use std.time
use std.str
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
        } else if ch == 10 {
            out = "$out\\n"
        } else if ch == 13 {
            out = "$out\\r"
        } else if ch == 9 {
            out = "$out\\t"
        } else if ch >= 32 {
            let sub = s.slice(i, i + 1)
            out = "$out$sub"
        }
        i = i + 1
    }
    out
}

fn hex_nibble(n: i64) -> str {
    let hex = "0123456789abcdef"
    let idx = n & 15
    hex.slice(idx, idx + 1)
}

fn hex8(v: i64) -> str {
    var out = ""
    var shift: i64 = 28
    while shift >= 0 {
        let nib = hex_nibble((v >> shift) & 15)
        out = "$out$nib"
        shift = shift - 4
    }
    out
}

fn hex16(v: i64) -> str {
    var out = ""
    var shift: i64 = 60
    while shift >= 0 {
        let nib = hex_nibble((v >> shift) & 15)
        out = "$out$nib"
        shift = shift - 4
    }
    out
}

fn basename(path: str) -> str {
    let n = path.len()
    var last: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 47 { last = i }
        i = i + 1
    }
    if last >= 0 && last + 1 < n {
        return path.slice(last + 1, n)
    }
    path.slice(0, n)
}

fn collect_files(dir: str, mut out: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    let n = entries.len()
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                collect_files(full, mut out)
            } else {
                out.push(full)
            }
        }
        i = i + 1
    }
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let target_dir = if sys.argc() > 1 { sys.arg(1) } else { "." }
    let generated_at = time.unix_sec()

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let n = files.len()
    var total_bytes: i64 = 0
    var chain_buf = "xuanji-grace-manifest-v1"
    var wy_acc: i64 = 1315423911
    var items_json = ""
    var included: i64 = 0

    var i: i64 = 0
    while i < n {
        let path = files.get(i)
        let sz = fs.file_size(path)
        if sz >= 0 {
            total_bytes = total_bytes + sz
            let name = basename(path)
            let raw = fs.read_bytes(path)
            let sha = crypto.sha256_bytes(raw)
            let crc = hex8(hash.crc32c_bytes(raw))
            wy_acc = hash.wyhash_u64(hash.wyhash_bytes(raw, wy_acc) ^ sz, wy_acc)

            if chain_buf.len() < 8192 {
                chain_buf = "$chain_buf|$crc:$sha"
            }

            if included < 24 {
                let jname = json_escape(name)
                let short_sha = sha.slice(0, 16)
                let entry = "{\"name\":\"$jname\",\"size_bytes\":$sz,\"crc32c\":\"$crc\",\"sha16\":\"$short_sha\"}"
                if included > 0 {
                    items_json = "$items_json,$entry"
                } else {
                    items_json = entry
                }
                included = included + 1
            }
        }
        i = i + 1
    }

    let root_sha = crypto.sha256_str(chain_buf)
    let wy_hex = hex16(wy_acc)
    let sig_payload = "XJ1|$n|$total_bytes|$wy_hex|$root_sha"
    let proof_b64 = enc.base64url_encode_str(sig_payload)
    let elapsed = time.unix_ms() - t0
    let jdir = json_escape(target_dir)

    println("{\"engine\":\"grace-0.3.8-manifest\",\"dir\":\"$jdir\",\"generated_at\":$generated_at,\"file_count\":$n,\"total_bytes\":$total_bytes,\"wyhash_digest\":\"$wy_hex\",\"root_sha256\":\"$root_sha\",\"proof_b64url\":\"$proof_b64\",\"items\":[$items_json],\"elapsed_ms\":$elapsed}")
    0
}
