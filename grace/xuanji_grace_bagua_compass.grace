// grace/xuanji_grace_bagua_compass.grace — 璇玑 · Grace 0.3.8 Wasm32 《山海仙途·周天星宿罗盘》引擎 (27th Grace Wasm32 · 90th Wasm32 · Module #124)
// Pure fixed-point 256x160 RGBA Immortal Bagua & 28-Mansion Star Compass (八卦方位 · 二十八宿星环 · 紫微中枢 · 鎏金指针)
// 4 astral styles: 0=紫微星盘, 1=青绿山海, 2=鎏金浑天, 3=朱砂玄盘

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
    let grain = (((px * 31 + py * 61 + (px ^ py) * 17) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 紫微星盘 (Deep astral indigo & brass gold)
    var bgr: i64 = 24;  var bgg: i64 = 30;  var bgb: i64 = 48
    var rg_r: i64 = 228; var rg_g: i64 = 190; var rg_b: i64 = 98
    var ac_r: i64 = 98;  var ac_g: i64 = 186; var ac_b: i64 = 168
    var nd_r: i64 = 204; var nd_g: i64 = 68;  var nd_b: i64 = 52

    if palette == 1 {
        // 青绿山海
        bgr = 236; bgg = 242; bgb = 232
        rg_r = 62;  rg_g = 114; rg_b = 98
        ac_r = 214; ac_g = 176; ac_b = 92
        nd_r = 186; nd_g = 64;  nd_b = 50
    } else if palette == 2 {
        // 鎏金浑天
        bgr = 246; bgg = 238; bgb = 220
        rg_r = 198; rg_g = 152; rg_b = 62
        ac_r = 148; ac_g = 104; ac_b = 46
        nd_r = 184; nd_g = 58;  nd_b = 44
    } else if palette == 3 {
        // 朱砂玄盘
        bgr = 36;  bgg = 22;  bgb = 26
        rg_r = 236; rg_g = 198; rg_b = 108
        ac_r = 196; ac_g = 68;  ac_b = 52
        nd_r = 248; nd_g = 224; nd_b = 138
    }

    let cx = w / 2
    let cy = h / 2
    let dx = px - cx
    let dy = py - cy
    let adx = abs_i(dx)
    let ady = abs_i(dy)
    let r2 = dx * dx + dy * dy

    var r: i64 = bgr + grain
    var g: i64 = bgg + grain
    var b: i64 = bgb + grain

    // Starfield on dark astral backdrops
    if (palette == 0 || palette == 3) && (((px * 73 + py * 137 + md * 29) & 127) == 0) {
        r = 246; g = 240; b = 216
    }

    // Concentric 28-Mansion & Bagua Compass Rings
    if (r2 >= 4480 && r2 <= 4760) || (r2 >= 3100 && r2 <= 3320) || (r2 >= 1650 && r2 <= 1820) || (r2 >= 480 && r2 <= 580) {
        r = rg_r; g = rg_g; b = rg_b
    } else if r2 < 4480 && r2 > 3320 {
        // 28-Mansion radial tick marks
        if ((adx * 3 == ady) || (ady * 3 == adx) || (adx == ady) || (adx <= 1) || (ady <= 1)) {
            r = ac_r; g = ac_g; b = ac_b
        }
    } else if r2 < 3100 && r2 > 1820 {
        // Bagua Trigram 3-bar glyphs at cardinal & diagonal sectors
        let on_card = (adx <= 8 && (ady == 46 || ady == 50 || ady == 54)) || (ady <= 8 && (adx == 46 || adx == 50 || adx == 54))
        if on_card {
            r = rg_r; g = rg_g; b = rg_b
        }
    }

    // Rotating Xuanji Compass Needle (rotates with mood 0..3)
    var on_needle = false
    if md == 0 {
        on_needle = (adx <= 2 && ady <= 46)
    } else if md == 1 {
        on_needle = (abs_i(dx - dy) <= 2 && adx <= 34)
    } else if md == 2 {
        on_needle = (ady <= 2 && adx <= 46)
    } else {
        on_needle = (abs_i(dx + dy) <= 2 && adx <= 34)
    }
    if on_needle {
        r = nd_r; g = nd_g; b = nd_b
    }

    // Central Taiji / Ziwei Pivot Gem
    if r2 <= 121 {
        r = rg_r; g = rg_g; b = rg_b
        if r2 <= 36 {
            r = 252; g = 246; b = 224
        }
    }

    // Classic brass border
    if px == 5 || px == w - 6 || py == 5 || py == h - 6 {
        r = rg_r; g = rg_g; b = rg_b
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
