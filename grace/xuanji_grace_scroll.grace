// grace/xuanji_grace_scroll.grace — 璇玑 · Grace 0.3.8 Wasm32 宋韵青绿山水手卷引擎
// Pure fixed-point 256x160 RGBA Song blue-green landscape handscroll with brocade borders, jade rollers & layered mist peaks
// 4 Song scroll palettes: 0=青绿千里, 1=浅绛秋山, 2=水墨烟岚, 3=泥金雪岭

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn abs_i(v: i64) -> i64 {
    if v < 0 { return 0 - v }
    v
}

fn tri_wave(x: i64, period: i64) -> i64 {
    let m = (x % period + period) % period
    let half = period / 2
    if m < half { m } else { period - m }
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, mood: i64) -> i64 {
    let grain = (((px * 37 + py * 67 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 青绿千里 (Wang Ximeng Song azurite & malachite on antique silk)
    var desk_r: i64 = 64;  var desk_g: i64 = 48;  var desk_b: i64 = 38
    var br_r: i64 = 202;   var br_g: i64 = 186;   var br_b: i64 = 152
    var sk_r: i64 = 242;   var sk_g: i64 = 234;   var sk_b: i64 = 212
    var m1_r: i64 = 52;    var m1_g: i64 = 114;   var m1_b: i64 = 98
    var m2_r: i64 = 42;    var m2_g: i64 = 84;    var m2_b: i64 = 108
    var wt_r: i64 = 222;   var wt_g: i64 = 224;   var wt_b: i64 = 210

    if palette == 1 {
        // 浅绛秋山 (Warm ochre & russet autumn peaks)
        sk_r = 246; sk_g = 236; sk_b = 216
        m1_r = 148; m1_g = 94;  m1_b = 62
        m2_r = 112; m2_g = 76;  m2_b = 58
        wt_r = 230; wt_g = 222; wt_b = 202
    } else if palette == 2 {
        // 水墨烟岚 (Monochrome Song ink wash)
        br_r = 214; br_g = 210; br_b = 200
        sk_r = 244; sk_g = 242; sk_b = 236
        m1_r = 78;  m1_g = 82;  m1_b = 84
        m2_r = 46;  m2_g = 50;  m2_b = 54
        wt_r = 228; wt_g = 230; wt_b = 226
    } else if palette == 3 {
        // 泥金雪岭 (Gold-leaf sky with indigo & snow peaks)
        br_r = 188; br_g = 158; br_b = 98
        sk_r = 236; sk_g = 214; sk_b = 154
        m1_r = 66;  m1_g = 82;  m1_b = 108
        m2_r = 238; m2_g = 240; m2_b = 244
        wt_r = 198; wt_g = 202; wt_b = 196
    }

    var r: i64 = desk_r
    var g: i64 = desk_g
    var b: i64 = desk_b

    // Left & right scroll roller rods (x in [8, 17] and [238, 247])
    let on_lrod = px >= 8 && px <= 17 && py >= 12 && py <= h - 12
    let on_rrod = px >= w - 18 && px <= w - 9 && py >= 12 && py <= h - 12
    if on_lrod || on_rrod {
        let rx = if on_lrod { px - 12 } else { px - (w - 13) }
        let rsh = 18 - abs_i(rx) * 6
        if py <= 20 || py >= h - 20 {
            // Celadon jade roller finials
            r = 128 + rsh; g = 166 + rsh; b = 148 + rsh
        } else {
            // Rosewood scroll shaft
            r = 96 + rsh; g = 58 + rsh; b = 42 + rsh
        }
    } else if px >= 18 && px <= w - 19 && py >= 18 && py <= h - 18 {
        // Brocade scroll mounting border
        let in_art = px >= 28 && px <= w - 29 && py >= 28 && py <= h - 28
        if !in_art {
            let pat = if ((px + py) & 7) == 0 || ((px - py) & 7) == 0 { 10 } else { 0 }
            r = br_r + pat; g = br_g + pat; b = br_b + pat
            if px == 27 || px == w - 28 || py == 27 || py == h - 27 {
                r = 196; g = 162; b = 88
            }
        } else {
            // Inner silk painting canvas (x in [28, 227], y in [28, 131])
            let shift = md * 23
            r = sk_r - (py - 28) / 8
            g = sk_g - (py - 28) / 9
            b = sk_b - (py - 28) / 10

            // Far mountain range ridge
            let h_far = 68 - tri_wave(px + shift, 88) * 5 / 8 - tri_wave(px * 2 + 17, 52) / 4
            if py >= h_far && py <= 104 {
                let depth = py - h_far
                r = m2_r + depth / 2
                g = m2_g + depth / 2
                b = m2_b + depth / 2
                if depth <= 2 {
                    r = r + 26; g = g + 28; b = b + 20
                }
            }

            // Drifting white mist band between far and near mountains
            let mist_y = 86 + ((px + md * 19) % 7) - 3
            if abs_i(py - mist_y) <= 5 {
                r = (r + sk_r) / 2
                g = (g + sk_g) / 2
                b = (b + sk_b) / 2
            }

            // Near mineral green mountain range
            let h_near = 94 - tri_wave(px + 31 + shift, 74) * 6 / 10 - tri_wave(px + 9, 36) / 3
            if py >= h_near && py <= 112 {
                let nd = py - h_near
                r = m1_r + nd / 3
                g = m1_g + nd / 3
                b = m1_b + nd / 4
                if nd <= 3 {
                    // Gold/ochre ridge highlight
                    r = r + 32; g = g + 28; b = b + 12
                }
            }

            // Calm river water at bottom (y in [108, 131]) with ripples
            if py >= 108 {
                let rip = if ((px + py * 3 + md * 5) & 15) == 0 { 14 } else { 0 }
                r = wt_r - (py - 108) / 2 + rip
                g = wt_g - (py - 108) / 2 + rip
                b = wt_b - (py - 108) / 3 + rip
            }

            // Vermilion collector seal inside lower-left of painting
            if px >= 34 && px <= 44 && py >= 116 && py <= 126 {
                let border = px == 34 || px == 44 || py == 116 || py == 126
                if border || ((px ^ py) & 1) == 0 {
                    r = 182; g = 66; b = 52
                }
            }
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
