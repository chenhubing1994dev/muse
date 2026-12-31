// grace/xuanji_grace_magic.grace — 璇玑 · Grace 0.3.8 作品匣二进制魔数真身校验原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Inspects real file magic bytes (PNG/JPEG/WebP/WAV/Wasm/ELF/PDF/Text) instead of trusting extensions
// Usage: xuanji-grace-magic <dir>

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
    var png_count: i64 = 0
    var jpeg_count: i64 = 0
    var webp_count: i64 = 0
    var wav_count: i64 = 0
    var wasm_count: i64 = 0
    var elf_count: i64 = 0
    var pdf_count: i64 = 0
    var text_count: i64 = 0
    var other_count: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            if sz >= 4 {
                let raw = fs.read_text(p)
                let rlen = raw.len()
                let plen = p.len()
                if rlen == 0 && plen >= 5 && p.slice(plen - 5, plen) == ".wasm" {
                    wasm_count = wasm_count + 1
                    i = i + 1
                    continue
                }
                if rlen < 4 {
                    other_count = other_count + 1
                    i = i + 1
                    continue
                }
                let b0 = raw.byte_at(0)
                let b1 = raw.byte_at(1)
                let b2 = raw.byte_at(2)
                let b3 = raw.byte_at(3)

                if b0 == 137 && b1 == 80 && b2 == 78 && b3 == 71 {
                    png_count = png_count + 1
                } else if b0 == 255 && b1 == 216 && b2 == 255 {
                    jpeg_count = jpeg_count + 1
                } else if b0 == 0 && b1 == 97 && b2 == 115 && b3 == 109 {
                    wasm_count = wasm_count + 1
                } else if b0 == 127 && b1 == 69 && b2 == 76 && b3 == 70 {
                    elf_count = elf_count + 1
                } else if b0 == 37 && b1 == 80 && b2 == 68 && b3 == 70 {
                    pdf_count = pdf_count + 1
                } else if b0 == 82 && b1 == 73 && b2 == 70 && b3 == 70 && rlen >= 12 {
                    let b8 = raw.byte_at(8)
                    let b9 = raw.byte_at(9)
                    let b10 = raw.byte_at(10)
                    let b11 = raw.byte_at(11)
                    if b8 == 87 && b9 == 65 && b10 == 86 && b11 == 69 {
                        wav_count = wav_count + 1
                    } else if b8 == 87 && b9 == 69 && b10 == 66 && b11 == 80 {
                        webp_count = webp_count + 1
                    } else {
                        other_count = other_count + 1
                    }
                } else if b0 >= 9 && b0 <= 126 && b1 >= 9 && b1 <= 126 {
                    text_count = text_count + 1
                } else {
                    other_count = other_count + 1
                }
            } else {
                other_count = other_count + 1
            }
        }
        i = i + 1
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"png\":$png_count,\"jpeg\":$jpeg_count,\"webp\":$webp_count,\"wav\":$wav_count,\"wasm\":$wasm_count,\"elf\":$elf_count,\"pdf\":$pdf_count,\"text\":$text_count,\"other\":$other_count,\"elapsedMs\":$elapsed}")
    0
}
