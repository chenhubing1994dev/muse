// grace/xuanji_grace_koi.grace — 璇玑 · Grace 0.3.8 Wasm32 宋韵荷塘双鲤引擎
// Pure fixed-point 256x160 RGBA Song lotus-pond twin koi with concentric water ripples & floating lotus pads
// 4 Song pond palettes: 0=青塘红鲤, 1=墨池金鳞, 2=荷韵碧波, 3=宣纸朱鲤

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn abs_i(v: i64) -> i64 {
    if v < 0 { return 0 - v }
    v
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, mood: i64) -> i64 {
    let grain = (((px * 37 + py * 61 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 青塘红鲤 (Celadon pond water with vermilion & white koi)
    var wt_r: i64 = 52;   var wt_g: i64 = 96;   var wt_b: i64 = 86
    var lp_r: i64 = 66;   var lp_g: i64 = 122;  var lp_b: i64 = 84
    var k1_r: i64 = 208;  var k1_g: i64 = 72;   var k1_b: i64 = 52
    var k2_r: i64 = 242;  var k2_g: i64 = 232;  var k2_b: i64 = 212
    var rp_r: i64 = 148;  var rp_g: i64 = 188;  var rp_b: i64 = 176

    if palette == 1 {
        // 墨池金鳞 (Ink-black pond with imperial gold koi)
        wt_r = 28;  wt_g = 36;  wt_b = 42
        lp_r = 48;  lp_g = 78;  lp_b = 64
        k1_r = 228; k1_g = 176; k1_b = 68
        k2_r = 242; k2_g = 214; k2_b = 132
        rp_r = 104; rp_g = 122; rp_b = 128
    } else if palette == 2 {
        // 荷韵碧波 (Misty turquoise water with coral & jade-white koi)
        wt_r = 78;  wt_g = 132; wt_b = 126
        lp_r = 56;  lp_g = 106; lp_b = 76
        k1_r = 218; k1_g = 94;  k1_b = 76
        k2_r = 246; k2_g = 240; k2_b = 226
        rp_r = 184; rp_g = 216; rp_b = 210
    } else if palette == 3 {
        // 宣纸朱鲤 (Warm ivory rice-paper wash with cinnabar koi)
        wt_r = 242; wt_g = 236; wt_b = 222
        lp_r = 98;  lp_g = 132; lp_b = 104
        k1_r = 188; k1_g = 62;  k1_b = 48
        k2_r = 214; k2_g = 158; k2_b = 76
        rp_r = 204; rp_g = 196; rp_b = 180
    }

    let cx = w / 2
    let cy = h / 2
    let dx = px - cx
    let dy = py - cy

    // Pond depth gradient
    var r: i64 = wt_r - (py / 12)
    var g: i64 = wt_g - (py / 14)
    var b: i64 = wt_b - (py / 16)

    // Concentric ripple rings around pond center (shifted by mood)
    let rx = px - (cx + (md - 1) * 14)
    let ry = py - (cy + (md & 1) * 8 - 4)
    let rr2 = rx * rx + ry * ry
    if (rr2 >= 676 && rr2 <= 784) || (rr2 >= 2116 && rr2 <= 2304) || (rr2 >= 4356 && rr2 <= 4624) {
        r = (r + rp_r) / 2
        g = (g + rp_g) / 2
        b = (b + rp_b) / 2
    }

    // Floating lotus pads (top-left and bottom-right corners)
    let p1x = px - 36; let p1y = py - 32
    let p1d = p1x * p1x + p1y * p1y
    if p1d <= 784 && !(p1x > 0 && abs_i(p1y) < p1x / 3) {
        let lsh = 14 - p1d / 72
        r = lp_r + lsh; g = lp_g + lsh; b = lp_b + lsh
        if p1d >= 676 { r = r - 18; g = g - 16; b = b - 14 }
    }
    let p2x = px - (w - 38); let p2y = py - (h - 30)
    let p2d = p2x * p2x + p2y * p2y
    if p2d <= 900 && !(p2x < 0 && abs_i(p2y) < (0 - p2x) / 3) {
        let lsh2 = 14 - p2d / 82
        r = lp_r + lsh2; g = lp_g + lsh2; b = lp_b + lsh2
        if p2d >= 784 { r = r - 18; g = g - 16; b = b - 14 }
    }

    // Upper Koi (vermilion, swimming right-to-left along curved arc)
    let u_x = px - (cx - 10)
    if u_x >= -52 && u_x <= 46 {
        let arc_y = (cy - 22) + ((u_x * u_x) / 140) - 6
        let dy1 = abs_i(py - arc_y)
        // Tapered fish body profile: head at u_x=-26, tail flare at u_x=38..46
        var half_b: i64 = 0
        if u_x < -26 {
            half_b = 11 - ((-26 - u_x) * 11) / 26
        } else if u_x <= 28 {
            half_b = 11 - ((u_x + 26) * 8) / 54
        } else {
            half_b = 3 + ((u_x - 28) * 9) / 18
        }
        if dy1 <= half_b {
            let shade = 18 - dy1 * 3
            r = k1_r + shade; g = k1_g + shade; b = k1_b + shade
            // White calico spot on koi back
            if ((u_x + 6) * (u_x + 6) + dy1 * dy1) <= 42 {
                r = k2_r; g = k2_g; b = k2_b
            }
            // Koi eye
            if abs_i(u_x + 34) <= 1 && abs_i(py - (arc_y - 3)) <= 1 {
                r = 24; g = 24; b = 28
            }
        }
    }

    // Lower Koi (ivory-gold, swimming left-to-right along lower arc)
    let l_x = px - (cx + 12)
    if l_x >= -46 && l_x <= 52 {
        let arc_y2 = (cy + 24) - ((l_x * l_x) / 140) + 6
        let dy2 = abs_i(py - arc_y2)
        var half_b2: i64 = 0
        if l_x > 26 {
            half_b2 = 11 - ((l_x - 26) * 11) / 26
        } else if l_x >= -28 {
            half_b2 = 11 - ((26 - l_x) * 8) / 54
        } else {
            half_b2 = 3 + ((-28 - l_x) * 9) / 18
        }
        if dy2 <= half_b2 {
            let shade2 = 16 - dy2 * 3
            r = k2_r + shade2; g = k2_g + shade2; b = k2_b + shade2
            // Vermilion spot on koi head (丹顶锦鲤)
            if ((l_x - 24) * (l_x - 24) + dy2 * dy2) <= 36 {
                r = k1_r; g = k1_g; b = k1_b
            }
            // Koi eye
            if abs_i(l_x - 34) <= 1 && abs_i(py - (arc_y2 + 3)) <= 1 {
                r = 24; g = 24; b = 28
            }
        }
    }

    // Vermilion seal chop (lower-left)
    if px >= 16 && px <= 28 && py >= h - 28 && py <= h - 16 {
        let border = px == 16 || px == 28 || py == h - 28 || py == h - 16
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
