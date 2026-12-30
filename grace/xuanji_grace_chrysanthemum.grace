// grace/xuanji_grace_chrysanthemum.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代东篱寒菊图引擎
// Pure fixed-point radial multi-petal Song chrysanthemum blooms + ink stems
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=宣纸秋菊, 1=墨香白菊, 2=金箔御菊, 3=朱砂丹菊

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

// Fast octant-folded angular hash to synthesize radial layered chrysanthemum petals
fn eval_chrys(px: i64, py: i64, cx: i64, cy: i64, rad: i64, rot: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    let d2 = dx * dx + dy * dy
    if d2 > (rad + 6) * (rad + 6) { return 0 }
    let d = isqrt(d2)
    if d <= rad / 4 { return 2 }

    // Symmetric angular wave from dx, dy ratio
    let ax = abs_i(dx)
    let ay = abs_i(dy)
    let sum = ax + ay + 1
    let u = (ax * 64) / sum
    let lobe = ((u + rot * 7) % 16)
    let petal_len = rad - abs_i(lobe - 8) * (rad / 18)
    if d <= petal_len {
        if lobe <= 2 || lobe >= 14 { return 3 }
        return 1
    }
    0
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, bloom: i64) -> i64 {
    let grain = (((px * 41 + py * 79 + (px ^ py) * 19) & 15) - 7) / 2
    let mist = (py * 18) / h
    let rot = bloom & 3

    var bg_r: i64 = 245 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 228 - mist
    var pt_r: i64 = 216; var pt_g: i64 = 166; var pt_b: i64 = 64
    var ed_r: i64 = 166; var ed_g: i64 = 114; var ed_b: i64 = 38
    var ct_r: i64 = 128; var ct_g: i64 = 74;  var ct_b: i64 = 32
    var st_r: i64 = 52;  var st_g: i64 = 78;  var st_b: i64 = 62

    if palette == 1 {
        // 墨香白菊
        bg_r = 236 - mist; bg_g = 238 - mist; bg_b = 234 - mist
        pt_r = 250; pt_g = 248; pt_b = 242
        ed_r = 166; ed_g = 170; ed_b = 164
        ct_r = 212; ct_g = 176; ct_b = 84
        st_r = 46;  st_g = 54;  st_b = 48
    } else if palette == 2 {
        // 金箔御菊
        bg_r = 24;  bg_g = 22;  bg_b = 26
        pt_r = 232; pt_g = 192; pt_b = 92
        ed_r = 154; ed_g = 118; ed_b = 44
        ct_r = 182; ct_g = 66;  ct_b = 52
        st_r = 86;  st_g = 104; st_b = 76
    } else if palette == 3 {
        // 朱砂丹菊
        bg_r = 246 - mist; bg_g = 238 - mist; bg_b = 226 - mist
        pt_r = 196; pt_g = 72;  pt_b = 54
        ed_r = 132; ed_g = 38;  ed_b = 28
        ct_r = 228; ct_g = 186; ct_b = 84
        st_r = 56;  st_g = 76;  st_b = 58
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Two slender stems climbing from bottom
    let s1x = 112 + ((h - py) * 12) / h
    let s2x = 156 - ((h - py) * 8) / h
    if (py >= 62 && abs_i(px - s1x) <= 2) || (py >= 94 && abs_i(px - s2x) <= 2) {
        r = st_r; g = st_g; b = st_b
    }

    // Two layered chrysanthemum blossoms
    var fl = eval_chrys(px, py, 124, 62, 34 + rot * 2, rot)
    if fl == 0 {
        fl = eval_chrys(px, py, 154, 98, 22 + rot, rot + 1)
    }

    if fl == 1 {
        r = pt_r; g = pt_g; b = pt_b
    } else if fl == 2 {
        r = ct_r; g = ct_g; b = ct_b
    } else if fl == 3 {
        r = ed_r; g = ed_g; b = ed_b
    }

    // Vermilion seal chop (lower-left)
    if px >= 16 && px <= 30 && py >= h - 30 && py <= h - 16 {
        let border = px == 16 || px == 30 || py == h - 30 || py == h - 16
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    4278190080 + fb * 65536 + fg * 256 + fr
}
