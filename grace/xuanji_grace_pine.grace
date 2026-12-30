// grace/xuanji_grace_pine.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代青松苍翠图引擎
// Pure fixed-point gnarled ink pine trunk, sweeping branches, fan-shaped needle tufts & misty peak
// Completes 岁寒三友 (松 · 竹 · 梅) in Grace 0.3.8 Wasm32
// 4 Song-craft palettes: 0=宣纸青松, 1=墨韵古松, 2=金箔御松, 3=朱砂晚松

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

// Fan-shaped pine needle cluster at (cx, cy) with radius rad
fn eval_tuft(px: i64, py: i64, cx: i64, cy: i64, rad: i64, breeze: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    if dy > 6 || dy < 0 - rad { return 0 }
    let d2 = dx * dx + dy * dy
    if d2 > rad * rad { return 0 }
    let d = isqrt(d2)
    // Fan rays radiating upward
    let ray = abs_i((dx * 5 + (breeze - 1) * dy) % 9)
    if ray < 3 && d >= 3 {
        if d > rad - 5 { return 2 }
        return 1
    }
    if d < 5 { return 1 }
    0
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, breeze: i64) -> i64 {
    let grain = (((px * 43 + py * 71 + (px ^ py) * 23) & 15) - 7) / 2
    let mist = (py * 22) / h
    let bz = breeze & 3

    // Default palette 0: 宣纸青松
    var bg_r: i64 = 244 - mist; var bg_g: i64 = 239 - mist; var bg_b: i64 = 228 - mist
    var mt_r: i64 = 198; var mt_g: i64 = 206; var mt_b: i64 = 200
    var tk_r: i64 = 62;  var tk_g: i64 = 52;  var tk_b: i64 = 44
    var nd_r: i64 = 46;  var nd_g: i64 = 88;  var nd_b: i64 = 72
    var hi_r: i64 = 78;  var hi_g: i64 = 122; var hi_b: i64 = 98

    if palette == 1 {
        // 墨韵古松
        bg_r = 236 - mist; bg_g = 236 - mist; bg_b = 232 - mist
        mt_r = 186; mt_g = 188; mt_b = 184
        tk_r = 38;  tk_g = 38;  tk_b = 36
        nd_r = 42;  nd_g = 48;  nd_b = 44
        hi_r = 76;  hi_g = 84;  hi_b = 78
    } else if palette == 2 {
        // 金箔御松
        bg_r = 26;  bg_g = 24;  bg_b = 28
        mt_r = 56;  mt_g = 52;  mt_b = 46
        tk_r = 112; tk_g = 86;  tk_b = 46
        nd_r = 196; nd_g = 160; nd_b = 72
        hi_r = 234; hi_g = 204; hi_b = 112
    } else if palette == 3 {
        // 朱砂晚松
        bg_r = 248 - mist; bg_g = 232 - mist; bg_b = 216 - mist
        mt_r = 216; mt_g = 182; mt_b = 166
        tk_r = 56;  tk_g = 42;  tk_b = 36
        nd_r = 52;  nd_g = 78;  nd_b = 64
        hi_r = 178; hi_g = 74;  hi_b = 58
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Distant misty mountain ridge
    let ridge = 114 + (((px * 3) % 80) - 40) * (((px * 3) % 80) - 40) / 95
    if py > ridge {
        r = mt_r; g = mt_g; b = mt_b
    }

    // Sweeping gnarled pine trunk rising from lower-left
    let t_wave = ((py * 13) / 100) % 2
    let trunk_cx = 64 + ((h - py) * 32) / h + (if t_wave == 0 { 4 } else { -3 })
    let trunk_w = 5 + (py * 4) / h
    if py >= 46 && abs_i(px - trunk_cx) <= trunk_w {
        let bark = ((px + py * 3) & 7) - 3
        r = tk_r + bark * 2; g = tk_g + bark * 2; b = tk_b + bark * 2
    }

    // Two horizontal reaching boughs
    let b1_y = 68 + ((px - 88) * 6) / 120
    if px >= 76 && px <= 198 && abs_i(py - b1_y) <= 3 {
        r = tk_r; g = tk_g; b = tk_b
    }
    let b2_y = 96 - ((px - 70) * 5) / 110
    if px >= 62 && px <= 162 && abs_i(py - b2_y) <= 2 {
        r = tk_r; g = tk_g; b = tk_b
    }

    // Fan-shaped pine needle tufts along the crown and boughs
    var nf = eval_tuft(px, py, 94, 52, 26, bz)
    if nf == 0 { nf = eval_tuft(px, py, 134, 62, 28, bz) }
    if nf == 0 { nf = eval_tuft(px, py, 174, 70, 24, bz) }
    if nf == 0 { nf = eval_tuft(px, py, 118, 92, 22, bz) }
    if nf == 0 { nf = eval_tuft(px, py, 152, 92, 20, bz) }
    if nf == 0 { nf = eval_tuft(px, py, 76, 62, 20, bz) }

    if nf == 1 {
        r = nd_r; g = nd_g; b = nd_b
    } else if nf == 2 {
        r = hi_r; g = hi_g; b = hi_b
    }

    // Vermilion seal chop (lower-right)
    if px >= w - 30 && px <= w - 16 && py >= h - 30 && py <= h - 16 {
        let border = px == w - 30 || px == w - 16 || py == h - 30 || py == h - 16
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
