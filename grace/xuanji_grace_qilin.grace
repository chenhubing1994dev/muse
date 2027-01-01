// grace/xuanji_grace_qilin.grace — 璇玑 · Grace 0.3.8 Wasm32 《山海经·中央麒麟踏云》引擎 (26th Grace Wasm32 · 81st Wasm32 · Module #118)
// Pure fixed-point 256x160 RGBA Central Qilin Auspicious Beast striding on Kunlun clouds (宫音土德 · 麒麟踏云 · 祥瑞金鳞)
// 4 mystic palettes: 0=昆仑金麟, 1=青绿祥瑞, 2=赤焰火麟, 3=墨玉镇岳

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
    let grain = (((px * 43 + py * 71 + (px ^ py) * 23) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 昆仑金麟 (Imperial brass-gold Qilin on warm ivory silk)
    var bgr: i64 = 244; var bgg: i64 = 237; var bgb: i64 = 220
    var q_r: i64 = 216; var q_g: i64 = 172; var q_b: i64 = 78
    var m_r: i64 = 182; var m_g: i64 = 66;  var m_b: i64 = 52
    var c_r: i64 = 68;  var c_g: i64 = 122; var c_b: i64 = 104

    if palette == 1 {
        // 青绿祥瑞
        bgr = 236; bgg = 242; bgb = 234
        q_r = 62;  q_g = 128; q_b = 108
        m_r = 218; m_g = 182; m_b = 94
        c_r = 52;  c_g = 96;  c_b = 112
    } else if palette == 2 {
        // 赤焰火麟
        bgr = 246; bgg = 232; bgb = 216
        q_r = 196; q_g = 72;  q_b = 48
        m_r = 246; m_g = 204; m_b = 96
        c_r = 148; c_g = 56;  c_b = 46
    } else if palette == 3 {
        // 墨玉镇岳
        bgr = 32;  bgg = 38;  bgb = 48
        q_r = 212; q_g = 182; q_b = 112
        m_r = 188; m_g = 72;  m_b = 58
        c_r = 62;  c_g = 92;  c_b = 88
    }

    let cx = w / 2
    var r: i64 = bgr - py / 10 + grain
    var g: i64 = bgg - py / 11 + grain
    var b: i64 = bgb - py / 12 + grain

    // Sacred Earth-Palace Halo Ring (中宫土德金轮)
    let hx = px - cx
    let hy = py - 74
    let hr2 = hx * hx + hy * hy
    if hr2 >= 2600 && hr2 <= 2900 {
        r = m_r; g = m_g; b = m_b
    } else if hr2 < 2600 {
        let glow = (2600 - hr2) / 150
        r = r + glow; g = g + glow; b = b + glow / 2
    }

    // Auspicious Kunlun Cloud Terrace at base (y in 118..148)
    if py >= 118 && py <= 148 {
        let wave = ((px / 16 + md) & 1) * 4
        if py >= 122 + wave && abs_i(px - cx) <= 96 {
            r = c_r + (py - 118) / 2 + grain
            g = c_g + (py - 118) / 2 + grain
            b = c_b + (py - 118) / 2 + grain
            if py <= 124 + wave {
                r = q_r; g = q_g; b = q_b
            }
        }
    }

    // Qilin Scaled Torso (striding right, center 124, 92)
    let bdx = px - 124
    let bdy = py - 92
    let body_r2 = (bdx * bdx * 100) / 1156 + (bdy * bdy * 100) / 361
    if body_r2 <= 100 {
        let s = 106 - body_r2 / 5
        r = (q_r * s) / 100 + grain
        g = (q_g * s) / 100 + grain
        b = (q_b * s) / 100 + grain
        // Dragon-scale diamond pattern (麒麟鳞甲)
        if (((px + py) % 7) == 0) || (((px - py + 256) % 7) == 0) {
            r = (r + m_r) / 2; g = (g + m_g) / 2; b = (b + m_b) / 2
        }
    }

    // Four prancing hooves + flame tufts (y in 98..126)
    if py >= 98 && py <= 126 {
        let dy_l = py - 98
        let leg1 = abs_i(px - (98 - dy_l / 3)) <= 4
        let leg2 = abs_i(px - (112 + dy_l / 4)) <= 4
        let leg3 = abs_i(px - (142 + dy_l / 3)) <= 4
        let leg4 = abs_i(px - (154 - dy_l / 5)) <= 4
        if leg1 || leg2 || leg3 || leg4 {
            r = q_r; g = q_g; b = q_b
            if py >= 121 {
                r = m_r; g = m_g; b = m_b
            }
        }
    }

    // Sweeping Qilin Flame Tail (left, x in 68..96, y in 66..96)
    if px >= 68 && px <= 96 && py >= 66 && py <= 96 {
        let ty = 86 - ((96 - px) * 14) / 28
        if abs_i(py - ty) <= 5 {
            r = m_r; g = m_g; b = m_b
        }
    }

    // Noble Neck, Dragon-Deer Head & Twin Golden Antlers (right, x in 144..186, y in 36..84)
    let ndx = px - 156
    let ndy = py - 74
    if ndx * ndx + ndy * ndy <= 225 {
        r = q_r; g = q_g; b = q_b
    }
    let hdx = px - 166
    let hdy = py - 58
    if (hdx * hdx * 100) / 324 + (hdy * hdy * 100) / 169 <= 100 {
        r = q_r + 10; g = q_g + 10; b = q_b + 8
        if abs_i(px - 172) <= 2 && abs_i(py - 56) <= 2 {
            r = m_r; g = m_g; b = m_b
        }
    }
    // Swept-back golden antlers (y in 32..52)
    if py >= 32 && py <= 52 {
        let a_off = (52 - py) / 2
        if abs_i(px - (160 - a_off)) <= 2 || abs_i(px - (152 - a_off)) <= 2 {
            r = 244; g = 212; b = 112
        }
    }

    // Classic brass border
    if px == 5 || px == w - 6 || py == 5 || py == h - 6 {
        r = 208; g = 174; b = 98
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
