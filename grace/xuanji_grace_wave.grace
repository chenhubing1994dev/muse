// grace/xuanji_grace_wave.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代海水江崖纹直绘引擎
// Pure fixed-point integer Seigaiha / Song-dynasty overlapping sea-wave brocade renderer
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=石青叠浪, 1=秘色天青, 2=鎏金沧海, 3=松烟墨潮

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn isqrt(n: i64) -> i64 {
    if n <= 0 { return 0 }
    var x: i64 = n
    var y: i64 = (x + 1) / 2
    while y < x {
        x = y
        y = (x + n / x) / 2
    }
    x
}

fn eval_arc_dist(px: i64, py: i64, cx: i64, cy: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    isqrt(dx * dx + dy * dy)
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, rhythm: i64) -> i64 {
    // 4 wave scales / rhythm shifts
    let rad: i64 = 28 + (rhythm & 3) * 4
    let step_x = rad * 2
    let step_y = rad / 2

    // Shift pattern slightly per rhythm
    let sx = px + (rhythm & 3) * 11
    let sy = py + (rhythm & 3) * 7

    // Find topmost (foreground) overlapping wave fan covering (sx, sy)
    let base_row = sy / step_y + 2
    var best_r: i64 = rad + 10
    var best_row: i64 = 0

    var dr: i64 = 0
    while dr < 5 {
        let row = base_row - dr
        let cy = row * step_y
        if sy <= cy && sy >= cy - rad {
            let offset = if (row & 1) == 1 { rad } else { 0 }
            let col = (sx - offset + rad) / step_x
            let cx = col * step_x + offset
            let dist = eval_arc_dist(sx, sy, cx, cy)
            if dist <= rad {
                best_r = dist
                best_row = row
                break
            }
        }
        dr = dr + 1
    }

    // Concentric ripple rings inside each Song sea-wave fan (4 rings)
    let ring = (best_r * 5) / rad
    let edge_mod = (best_r * 5) - ring * rad
    let is_crest = edge_mod < (rad / 4) || best_r >= rad - 2

    // Subtle silk weave & vertical depth gradient
    let weave = (((px * 31 + py * 67 + (px ^ py) * 13) & 7) - 3)
    let grad = (py * 28) / h

    var r: i64 = 48
    var g: i64 = 84
    var b: i64 = 80

    if palette == 0 {
        // 石青叠浪: mineral azurite + Song celadon + warm gold crest
        if is_crest {
            r = 224 - grad / 2; g = 204 - grad / 2; b = 158 - grad / 3
        } else if (ring & 1) == 0 {
            r = 44 + ring * 10 - grad / 2; g = 88 + ring * 12 - grad / 2; b = 96 + ring * 10 - grad / 3
        } else {
            r = 68 + ring * 9 - grad / 2; g = 114 + ring * 10 - grad / 2; b = 110 + ring * 8 - grad / 3
        }
    } else if palette == 1 {
        // 秘色天青: Song Ru/Yue celadon porcelain + ivory crest
        if is_crest {
            r = 244 - grad / 3; g = 241 - grad / 3; b = 230 - grad / 3
        } else if (ring & 1) == 0 {
            r = 126 + ring * 12 - grad / 2; g = 166 + ring * 10 - grad / 2; b = 154 + ring * 10 - grad / 2
        } else {
            r = 96 + ring * 11 - grad / 2; g = 140 + ring * 10 - grad / 2; b = 128 + ring * 9 - grad / 2
        }
    } else if palette == 2 {
        // 鎏金沧海: obsidian indigo sea + 24K burnished gold waves
        if is_crest {
            r = 228 - grad / 3; g = 192 - grad / 2; b = 114 - grad / 2
        } else if (ring & 1) == 0 {
            r = 26 + ring * 8; g = 34 + ring * 9; b = 48 + ring * 10
        } else {
            r = 42 + ring * 9; g = 50 + ring * 8; b = 62 + ring * 9
        }
    } else {
        // 松烟墨潮: Xuan paper ivory + pine-soot ink wash waves
        if is_crest {
            r = 245 - grad / 3; g = 240 - grad / 3; b = 228 - grad / 3
        } else if (ring & 1) == 0 {
            let ink = 62 + ring * 26 - grad / 2
            r = ink; g = ink + 2; b = ink
        } else {
            let ink = 108 + ring * 22 - grad / 2
            r = ink; g = ink + 1; b = ink - 4
        }
    }

    // Gentle row shimmer
    let row_tint = ((best_row & 3) - 1) * 4
    let fr = clamp255(r + weave + row_tint)
    let fg = clamp255(g + weave + row_tint)
    let fb = clamp255(b + weave + row_tint)
    // Pack as little-endian Uint32 RGBA (0xFF000000 | b<<16 | g<<8 | r)
    4278190080 + fb * 65536 + fg * 256 + fr
}
