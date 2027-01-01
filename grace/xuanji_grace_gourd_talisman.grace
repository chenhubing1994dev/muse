// grace/xuanji_grace_gourd_talisman.grace — 璇玑 · Grace 0.3.8 Wasm32 《东方仙术·紫金红葫芦》引擎 (28th Grace Wasm32 · 95th Wasm32 · Module #130)
// Pure fixed-point 256x160 RGBA Immortal Purple-Gold Gourd gathering celestial qi (紫金葫芦 · 红绳流苏 · 葫芦口收灵气 · 仙云金环)
// 4 treasures: 0=紫金葫芦, 1=青玉灵葫, 2=鎏金宝葫, 3=玄墨酒葫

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
    let grain = (((px * 37 + py * 67 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 紫金红葫芦
    var bgr: i64 = 244; var bgg: i64 = 237; var bgb: i64 = 222
    var gr_r: i64 = 166; var gr_g: i64 = 52;  var gr_b: i64 = 54
    var au_r: i64 = 232; var au_g: i64 = 192; var au_b: i64 = 96
    var qi_r: i64 = 112; var qi_g: i64 = 212; var qi_b: i64 = 188

    if palette == 1 {
        // 青玉灵葫
        bgr = 236; bgg = 242; bgb = 234
        gr_r = 66;  gr_g = 142; gr_b = 118
        au_r = 224; au_g = 186; au_b = 96
        qi_r = 244; qi_g = 214; qi_b = 124
    } else if palette == 2 {
        // 鎏金宝葫
        bgr = 28;  bgg = 26;  bgb = 38
        gr_r = 212; gr_g = 166; gr_b = 68
        au_r = 252; au_g = 228; au_b = 136
        qi_r = 236; qi_g = 128; qi_b = 76
    } else if palette == 3 {
        // 玄墨酒葫
        bgr = 240; bgg = 236; bgb = 226
        gr_r = 52;  gr_g = 56;  gr_b = 64
        au_r = 198; au_g = 68;  au_b = 52
        qi_r = 96;  qi_g = 152; qi_b = 142
    }

    let cx = w / 2
    let dx = px - cx
    let adx = abs_i(dx)

    var r: i64 = bgr + grain
    var g: i64 = bgg + grain
    var b: i64 = bgb + grain

    // Swirling celestial qi funnel streaming into gourd mouth (y in 12..54)
    if py >= 12 && py <= 54 {
        let sway = (((py / 5) + md * 2) & 3) - 1
        let funnel_w = 2 + (54 - py) / 2
        if abs_i(dx - sway * 3) <= funnel_w && (((px + py) % 4) <= 1) {
            r = (r + qi_r * 2) / 3
            g = (g + qi_g * 2) / 3
            b = (b + qi_b * 2) / 3
        }
    }

    // Sacred Halo Ring behind gourd (128, 92)
    let hr2 = dx * dx + (py - 92) * (py - 92)
    if hr2 >= 2500 && hr2 <= 2760 {
        r = au_r; g = au_g; b = au_b
    }

    // Gourd Lower Bulb (center 128, 114, rx=34, ry=28)
    let low_r2 = (dx * dx * 100) / 1156 + ((py - 114) * (py - 114) * 100) / 784
    // Gourd Upper Bulb (center 128, 72, rx=22, ry=20)
    let up_r2 = (dx * dx * 100) / 484 + ((py - 72) * (py - 72) * 100) / 400
    // Gourd Neck & Mouth (y in 46..56, adx <= 8)
    let on_neck = (py >= 46 && py <= 56 && adx <= 8)

    if low_r2 <= 100 || up_r2 <= 100 || on_neck {
        let shade = 114 - (adx * 32) / 36
        r = (gr_r * shade) / 100 + grain
        g = (gr_g * shade) / 100 + grain
        b = (gr_b * shade) / 100 + grain
        // Specular porcelain highlight on left side
        if dx >= -16 && dx <= -6 && ((py >= 64 && py <= 78) || (py >= 102 && py <= 122)) {
            r = (r + 250) / 2
            g = (g + 244) / 2
            b = (b + 226) / 2
        }
        // Golden mouth lip
        if py == 46 || py == 47 || py == 55 {
            r = au_r; g = au_g; b = au_b
        }
    }

    // Crimson Silk Waist Cord & Flying Tassel Ribbon (y in 88..94)
    if py >= 88 && py <= 94 && adx <= 18 {
        r = au_r; g = au_g; b = au_b
        if py == 90 || py == 91 {
            r = 196; g = 52; b = 42
        }
    }
    if py >= 92 && py <= 132 && dx >= 14 && dx <= 54 {
        let ry = 92 + ((dx - 14) * 32) / 40 + md * 2
        if abs_i(py - ry) <= 2 {
            r = 196; g = 52; b = 42
        }
    }

    // Classic brass border
    if px == 5 || px == w - 6 || py == 5 || py == h - 6 {
        r = au_r; g = au_g; b = au_b
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
