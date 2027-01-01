// grace/xuanji_grace_shanhai_map.grace — 璇玑 · Grace 0.3.8 Wasm32 《山海经》四海神山青绿舆图引擎 (25th Grace Wasm32 · 76th Wasm32 · Module #112)
// Pure fixed-point 256x160 RGBA Classic of Mountains and Seas mineral-pigment cartography
// 4 mythic realms: 0=南山青丘, 1=西山昆仑, 2=北山钟岭, 3=东海蓬莱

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
    let grain = (((px * 37 + py * 73 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 南山青丘 (Celadon & mineral malachite peaks on warm silk parchment)
    var sk_r: i64 = 240; var sk_g: i64 = 234; var sk_b: i64 = 216
    var pk1_r: i64 = 68; var pk1_g: i64 = 122; var pk1_b: i64 = 104
    var pk2_r: i64 = 44; var pk2_g: i64 = 92;  var pk2_b: i64 = 84
    var sea_r: i64 = 52; var sea_g: i64 = 104; var sea_b: i64 = 114
    var au_r: i64 = 216; var au_g: i64 = 178; var au_b: i64 = 94

    if palette == 1 {
        // 西山昆仑 (Imperial gold-ochre & lapis Kunlun summits)
        sk_r = 244; sk_g = 232; sk_b = 206
        pk1_r = 166; pk1_g = 126; pk1_b = 72
        pk2_r = 62;  pk2_g = 86;  pk2_b = 124
        sea_r = 56;  sea_g = 84;  sea_b = 118
        au_r = 236;  au_g = 196;  au_b = 102
    } else if palette == 2 {
        // 北山钟岭 (Obsidian indigo night illuminated by Zhulong crimson glow)
        sk_r = 34;  sk_g = 36;  sk_b = 52
        pk1_r = 96; pk1_g = 52; pk1_b = 54
        pk2_r = 52; pk2_g = 42; pk2_b = 58
        sea_r = 28; sea_g = 44; sea_b = 64
        au_r = 228; au_g = 118; au_b = 76
    } else if palette == 3 {
        // 东海蓬莱 (Jade sea mist & immortal cinnabar clouds)
        sk_r = 232; sk_g = 240; sk_b = 236
        pk1_r = 76; pk1_g = 136; pk1_b = 124
        pk2_r = 54; pk2_g = 110; pk2_b = 106
        sea_r = 44; sea_g = 118; sea_b = 124
        au_r = 206; au_g = 94;  au_b = 72
    }

    let cx = w / 2
    let sea_y = 112
    var r: i64 = sk_r - (py / 6) + grain
    var g: i64 = sk_g - (py / 7) + grain
    var b: i64 = sk_b - (py / 8) + grain

    // Twin celestial orbs: Fusang Sun (left) & Ruomu Moon (right)
    let sx = px - (44 + md * 4)
    let sy = py - 30
    if sx * sx + sy * sy <= 144 {
        r = 212; g = 74; b = 52
        if sx * sx + sy * sy <= 49 {
            r = 242; g = 192; b = 102
        }
    }
    let mx = px - (210 - md * 4)
    let my = py - 32
    if mx * mx + my * my <= 121 {
        r = 246; g = 240; b = 218
    }

    // Golden celestial meridian compass arc behind sacred peaks
    let dx = px - cx
    let dy = py - 84
    let r2 = dx * dx + dy * dy
    if r2 >= 2400 && r2 <= 2680 && py < sea_y {
        r = au_r; g = au_g; b = au_b
    }

    // Distant Kunlun / Penglai triple-summit mountain range
    if py < sea_y {
        let m_left = 54 + ((px - 72) * (px - 72)) / 92 + md * 2
        let m_mid = 36 + ((px - 128) * (px - 128)) / 78
        let m_right = 56 + ((px - 186) * (px - 186)) / 96 + (3 - md) * 2
        let far_h = if m_left < m_right { m_left } else { m_right }
        if py >= far_h {
            let rim = py - far_h
            r = pk2_r + rim / 3 + grain
            g = pk2_g + rim / 3 + grain
            b = pk2_b + rim / 3 + grain
            if rim <= 2 {
                r = au_r; g = au_g; b = au_b
            }
        }
        if py >= m_mid {
            let rim = py - m_mid
            r = pk1_r + rim / 4 + grain
            g = pk1_g + rim / 4 + grain
            b = pk1_b + rim / 4 + grain
            if rim <= 2 {
                r = au_r; g = au_g; b = au_b
            }
        }
        // Floating auspicious cloud ribbons around mid-mountain waist
        let c1 = abs_i(py - 88) <= 3 && px >= 36 && px <= 112 && (((px + md * 7) / 8) & 1) == 0
        let c2 = abs_i(py - 96) <= 3 && px >= 146 && px <= 224 && (((px + md * 5) / 8) & 1) == 0
        if c1 || c2 {
            r = (r + 244) / 2
            g = (g + 238) / 2
            b = (b + 220) / 2
        }
    } else {
        // Four Seas (四海) concentric wave scales
        let wy = py - sea_y
        let cell_x = (px + (wy / 8) * 10 + md * 3) % 20
        let cell_y = wy % 10
        let wx = cell_x - 10
        let wr2 = wx * wx + cell_y * cell_y
        r = sea_r - wy / 3 + grain
        g = sea_g - wy / 3 + grain
        b = sea_b - wy / 4 + grain
        if wr2 >= 64 && wr2 <= 96 {
            r = au_r; g = au_g; b = au_b
        } else if wr2 >= 25 && wr2 <= 42 {
            r = (r + 232) / 2
            g = (g + 236) / 2
            b = (b + 228) / 2
        }
    }

    // Cartographic vermilion stamp (山海印) at bottom-right corner
    if px >= 224 && px <= 242 && py >= 126 && py <= 144 {
        r = 182; g = 66; b = 52
        if px == 224 || px == 242 || py == 126 || py == 144 {
            r = 228; g = 188; b = 104
        } else if ((px + py) & 3) == 0 {
            r = 246; g = 240; b = 228
        }
    }

    // Classic brass map frame
    if px == 5 || px == w - 6 || py == 5 || py == h - 6 {
        r = au_r; g = au_g; b = au_b
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
