// grace/xuanji_grace_pagoda.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代飞檐宝塔图引擎
// Pure fixed-point 5-story Song pagoda, upturned eaves, finial spire, lantern glow & crescent moon
// 4 Song-craft palettes: 0=宣纸青塔, 1=月夜铁塔, 2=金箔宝塔, 3=朱砂绛塔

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
    let grain = (((px * 37 + py * 67 + (px ^ py) * 23) & 15) - 7) / 2
    let mist = (py * 24) / h
    let md = mood & 3
    let cx: i64 = w / 2

    // Default palette 0: 宣纸青塔
    var bg_r: i64 = 242 - mist; var bg_g: i64 = 238 - mist; var bg_b: i64 = 228 - mist
    var pg_r: i64 = 58;  var pg_g: i64 = 84;  var pg_b: i64 = 74
    var rf_r: i64 = 40;  var rf_g: i64 = 58;  var rf_b: i64 = 52
    var lt_r: i64 = 224; var lt_g: i64 = 182; var lt_b: i64 = 88
    var mn_r: i64 = 248; var mn_g: i64 = 242; var mn_b: i64 = 222
    var mt_r: i64 = 198; var mt_g: i64 = 204; var mt_b: i64 = 196

    if palette == 1 {
        // 月夜铁塔
        bg_r = 26 + mist / 2; bg_g = 32 + mist / 2; bg_b = 42 + mist / 2
        pg_r = 58;  pg_g = 62;  pg_b = 70
        rf_r = 34;  rf_g = 36;  rf_b = 42
        lt_r = 238; lt_g = 196; lt_b = 102
        mn_r = 248; mn_g = 244; mn_b = 224
        mt_r = 44;  mt_g = 48;  mt_b = 58
    } else if palette == 2 {
        // 金箔宝塔
        bg_r = 24;  bg_g = 22;  bg_b = 26
        pg_r = 166; pg_g = 132; pg_b = 62
        rf_r = 212; rf_g = 176; rf_b = 88
        lt_r = 248; lt_g = 226; lt_b = 148
        mn_r = 236; mn_g = 198; mn_b = 104
        mt_r = 52;  mt_g = 46;  mt_b = 38
    } else if palette == 3 {
        // 朱砂绛塔
        bg_r = 246 - mist; bg_g = 234 - mist; bg_b = 220 - mist
        pg_r = 156; pg_g = 58;  pg_b = 46
        rf_r = 88;  rf_g = 38;  rf_b = 34
        lt_r = 232; lt_g = 188; lt_b = 86
        mn_r = 250; mn_g = 242; mn_b = 226
        mt_r = 208; mt_g = 186; mt_b = 172
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Crescent moon in upper right/left depending on mood
    let moon_x: i64 = if (md & 1) == 0 { 196 } else { 58 }
    let moon_y: i64 = 34 + (md * 4)
    let mdx = px - moon_x
    let mdy = py - moon_y
    let cdx = px - (moon_x + 5)
    let cdy = py - (moon_y - 2)
    if mdx * mdx + mdy * mdy <= 169 && cdx * cdx + cdy * cdy > 144 {
        r = mn_r; g = mn_g; b = mn_b
    }

    // Distant misty hills at bottom
    let ridge = 126 + (((px + md * 19) % 72) - 36) * (((px + md * 19) % 72) - 36) / 140
    if py >= ridge {
        r = mt_r; g = mt_g; b = mt_b
    }

    let dx = abs_i(px - cx)

    // Golden spire finial (刹顶) at top
    if py >= 12 && py < 36 && dx <= 1 + (py - 12) / 12 {
        r = lt_r; g = lt_g; b = lt_b
    }
    if py >= 22 && py <= 24 && dx <= 4 {
        r = lt_r; g = lt_g; b = lt_b
    }

    // 5 tapered stories from top (tier 0) to bottom (tier 4)
    var tier: i64 = 0
    while tier < 5 {
        let ty0 = 36 + tier * 22
        let ty1 = ty0 + 22
        if py >= ty0 && py < ty1 {
            let local_y = py - ty0
            let body_w = 10 + tier * 5
            let eave_w = body_w + 8 + tier
            // Upturned roof eave in top 7 px of each story
            if local_y < 7 {
                let sweep = (7 - local_y) * 2
                let rw = eave_w - sweep
                if dx <= rw {
                    r = rf_r; g = rf_g; b = rf_b
                } else if local_y >= 2 && local_y <= 4 && dx <= rw + 3 {
                    r = rf_r; g = rf_g; b = rf_b
                }
            } else if dx <= body_w {
                r = pg_r; g = pg_g; b = pg_b
                // Warm arched lantern doorway on each tier
                if local_y >= 11 && local_y <= 18 && dx <= 3 {
                    r = lt_r; g = lt_g; b = lt_b
                }
                // Subtle corner pilaster shading
                if dx == body_w || dx == body_w - 1 {
                    r = rf_r; g = rf_g; b = rf_b
                }
            }
        }
        tier = tier + 1
    }

    // Stone plinth foundation
    if py >= 146 && py <= 154 && dx <= 38 {
        r = rf_r; g = rf_g; b = rf_b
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
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
