// grace/xuanji_grace_orchid.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代幽谷清兰图引擎
// Pure fixed-point graceful arching orchid blades + delicate 3-petal blossom clusters
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=宣纸素兰, 1=青绿蕙兰, 2=金箔幽兰, 3=朱砂春兰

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

fn eval_orchid_blade(px: i64, py: i64, x0: i64, y0: i64, dir: i64, arch: i64, reach: i64) -> bool {
    let dx = (px - x0) * dir
    if dx < 0 || dx > reach { return false }
    // Graceful parabolic arc curving upward then drooping softly at the tip
    let t = (dx * 100) / reach
    let curve_y = y0 - (arch * t * (100 - t)) / 2500 - (dx * 16) / 100
    let w = 3 - (t / 38)
    if w < 1 { return abs_i(py - curve_y) == 0 }
    abs_i(py - curve_y) <= w
}

fn eval_orchid_flower(px: i64, py: i64, cx: i64, cy: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    if dx * dx + dy * dy > 225 { return 0 }
    if isqrt(dx * dx + dy * dy) <= 2 { return 2 }
    // 3 elegant splayed lanceolate petals
    if abs_i(dy + dx / 2) <= 2 && abs_i(dx) <= 11 { return 1 }
    if abs_i(dy - dx / 2) <= 2 && abs_i(dx) <= 10 { return 1 }
    if abs_i(dx) <= 2 && dy >= -11 && dy <= 4 { return 1 }
    0
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, breeze: i64) -> i64 {
    let grain = (((px * 53 + py * 89 + (px ^ py) * 17) & 15) - 7) / 2
    let mist = (py * 18) / h
    let sway = (breeze & 3) * 8

    var bg_r: i64 = 245 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 228 - mist
    var lf_r: i64 = 42;  var lf_g: i64 = 48;  var lf_b: i64 = 44
    var fl_r: i64 = 112; var fl_g: i64 = 132; var fl_b: i64 = 118
    var ct_r: i64 = 182; var ct_g: i64 = 66;  var ct_b: i64 = 52

    if palette == 1 {
        // 青绿蕙兰
        bg_r = 238 - mist; bg_g = 243 - mist; bg_b = 236 - mist
        lf_r = 46;  lf_g = 96;  lf_b = 78
        fl_r = 148; fl_g = 186; fl_b = 152
        ct_r = 208; ct_g = 166; ct_b = 78
    } else if palette == 2 {
        // 金箔幽兰
        bg_r = 24;  bg_g = 28;  bg_b = 34
        lf_r = 198; lf_g = 168; lf_b = 104
        fl_r = 238; fl_g = 216; fl_b = 154
        ct_r = 182; ct_g = 66;  ct_b = 52
    } else if palette == 3 {
        // 朱砂春兰
        bg_r = 246 - mist; bg_g = 238 - mist; bg_b = 226 - mist
        lf_r = 142; lf_g = 58;  lf_b = 48
        fl_r = 214; fl_g = 98;  fl_b = 84
        ct_r = 216; ct_g = 178; ct_b = 88
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Base tuft emerging from lower-left mossy bank
    let rx = 74
    let ry = h - 18
    let b1 = eval_orchid_blade(px, py, rx, ry, 1, 78 + sway, 134)
    let b2 = eval_orchid_blade(px, py, rx + 4, ry, 1, 96, 98 + sway)
    let b3 = eval_orchid_blade(px, py, rx - 2, ry, 1, 56, 152)
    let b4 = eval_orchid_blade(px, py, rx - 4, ry, -1, 48 + sway / 2, 58)
    let b5 = eval_orchid_blade(px, py, rx + 10, ry, 1, 68 - sway / 2, 74)

    if b1 || b2 || b3 || b4 || b5 {
        let wash = (py * 18) / h
        r = lf_r + wash; g = lf_g + wash; b = lf_b + wash
    }

    // Two slender arching flower stalks + blossoms
    var fl = eval_orchid_flower(px, py, 136 + sway / 2, 62)
    if fl == 0 { fl = eval_orchid_flower(px, py, 174 - sway / 3, 78) }
    if fl == 0 { fl = eval_orchid_flower(px, py, 108, 48 + sway / 3) }

    if fl == 1 {
        r = fl_r; g = fl_g; b = fl_b
    } else if fl == 2 {
        r = ct_r; g = ct_g; b = ct_b
    }

    // Vermilion seal chop (lower-right)
    if px >= w - 28 && px <= w - 14 && py >= h - 28 && py <= h - 14 {
        let border = px == w - 28 || px == w - 14 || py == h - 28 || py == h - 14
        if border || ((px + py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    4278190080 + fb * 65536 + fg * 256 + fr
}
