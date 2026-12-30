// grace/xuanji_grace_plum.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代暗香疏影梅花图引擎
// Pure fixed-point gnarled ink plum branch + 5-petal blossoms + golden stamens
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=宣纸红梅, 1=月下白梅, 2=金箔腊梅, 3=青绿春梅

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn abs_i(v: i64) -> i64 {
    if v < 0 { return 0 - v }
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

// Evaluate distance to a 5-petal plum blossom centered at (cx, cy)
// Returns: 0=outside, 1=petal, 2=calyx/center stamen
fn eval_blossom(px: i64, py: i64, cx: i64, cy: i64, rad: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    let d2 = dx * dx + dy * dy
    if d2 > (rad * 2) * (rad * 2) { return 0 }
    let d = isqrt(d2)
    if d <= 2 { return 2 }

    // 5 approximate petal lobes using unit offsets around center
    let p0 = isqrt((dx) * (dx) + (dy + rad) * (dy + rad))
    let p1 = isqrt((dx - (rad * 95) / 100) * (dx - (rad * 95) / 100) + (dy + (rad * 31) / 100) * (dy + (rad * 31) / 100))
    let p2 = isqrt((dx - (rad * 59) / 100) * (dx - (rad * 59) / 100) + (dy - (rad * 81) / 100) * (dy - (rad * 81) / 100))
    let p3 = isqrt((dx + (rad * 59) / 100) * (dx + (rad * 59) / 100) + (dy - (rad * 81) / 100) * (dy - (rad * 81) / 100))
    let p4 = isqrt((dx + (rad * 95) / 100) * (dx + (rad * 95) / 100) + (dy + (rad * 31) / 100) * (dy + (rad * 31) / 100))

    let pr = (rad * 72) / 100
    if p0 <= pr || p1 <= pr || p2 <= pr || p3 <= pr || p4 <= pr {
        return 1
    }
    0
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, season: i64) -> i64 {
    let grain = (((px * 47 + py * 83 + (px ^ py) * 23) & 15) - 7) / 2
    let mist = (py * 20) / h
    let sft = (season & 3) * 14

    // Palette setup: bg, branch, petal, stamen
    var bg_r: i64 = 245 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 228 - mist
    var br_r: i64 = 48;  var br_g: i64 = 42;  var br_b: i64 = 38
    var pt_r: i64 = 196; var pt_g: i64 = 66;  var pt_b: i64 = 58
    var st_r: i64 = 222; var st_g: i64 = 186; var st_b: i64 = 96

    if palette == 1 {
        // 月下白梅
        bg_r = 24;  bg_g = 34;  bg_b = 46
        br_r = 38;  br_g = 42;  br_b = 48
        pt_r = 242; pt_g = 240; pt_b = 234
        st_r = 216; st_g = 182; st_b = 104
    } else if palette == 2 {
        // 金箔腊梅
        bg_r = 26;  bg_g = 24;  bg_b = 28
        br_r = 66;  br_g = 52;  br_b = 38
        pt_r = 226; pt_g = 188; pt_b = 88
        st_r = 176; st_g = 58;  st_b = 46
    } else if palette == 3 {
        // 青绿春梅
        bg_r = 236 - mist; bg_g = 242 - mist; bg_b = 234 - mist
        br_r = 58;  br_g = 76;  br_b = 64
        pt_r = 236; pt_g = 144; pt_b = 142
        st_r = 212; st_g = 172; st_b = 76
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // 0. Pale moon halo behind branch on moonlit white-plum palette
    if palette == 1 {
        let md = isqrt((px - 196) * (px - 196) + (py - 46) * (py - 46))
        if md <= 28 {
            r = 236; g = 232; b = 216
        } else if md <= 44 {
            let halo = (44 - md) * 3
            r = bg_r + halo; g = bg_g + halo; b = bg_b + halo
        }
    }

    // 1. Diagonal gnarled main plum branch sweeping lower-left -> upper-right
    let by = h - 22 - (px * 108) / w + ((px * px) / 2800) - 8
    let bw = 5 - (px * 3) / w
    if abs_i(py - by) <= bw {
        let bark = (((px * 17 + py * 29) & 7) - 3) * 3
        r = br_r + bark; g = br_g + bark; b = br_b + bark
    }

    // Secondary twig ascending left-center -> upper-center
    if px >= 54 && px <= 164 {
        let ty = 122 - ((px - 54) * 78) / 110
        if abs_i(py - ty) <= 2 {
            r = br_r; g = br_g; b = br_b
        }
    }

    // Secondary twig descending right-center
    if px >= 130 && px <= 228 {
        let ty2 = 74 + ((px - 130) * 44) / 98
        if abs_i(py - ty2) <= 2 {
            r = br_r; g = br_g; b = br_b
        }
    }

    // 2. Five scattered five-petal plum blossoms (shifted slightly by season)
    var bl = eval_blossom(px, py, 64 + sft / 2, 114 - sft / 3, 10)
    if bl == 0 { bl = eval_blossom(px, py, 116 - sft / 3, 78 + sft / 4, 12) }
    if bl == 0 { bl = eval_blossom(px, py, 152 + sft / 4, 46 + sft / 3, 9) }
    if bl == 0 { bl = eval_blossom(px, py, 194 - sft / 3, 96 - sft / 4, 11) }
    if bl == 0 { bl = eval_blossom(px, py, 218 - sft / 2, 54 + sft / 4, 8) }

    if bl == 1 {
        r = pt_r; g = pt_g; b = pt_b
    } else if bl == 2 {
        r = st_r; g = st_g; b = st_b
    }

    // 3. Vermilion artist seal chop (lower-right)
    if px >= w - 30 && px <= w - 16 && py >= h - 30 && py <= h - 16 {
        let border = px == w - 30 || px == w - 16 || py == h - 30 || py == h - 16
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    4278190080 + fb * 65536 + fg * 256 + fr
}
