// grace/xuanji_grace_bridge.grace — 璇玑 · Grace 0.3.8 Wasm32 汴河虹桥引擎
// Pure fixed-point Song Rainbow Bridge (虹桥), curved timber arch, vermilion rail, river reflection & willow
// 4 Song-craft palettes: 0=宣纸汴河, 1=青绿烟波, 2=暮金秋桥, 3=月夜水乡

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
    let grain = (((px * 31 + py * 53 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3
    let cx = w / 2
    let mist = (py * 20) / h

    // Default palette 0: 宣纸汴河
    var sky_r: i64 = 246 - mist; var sky_g: i64 = 241 - mist; var sky_b: i64 = 230 - mist
    var wat_r: i64 = 212; var wat_g: i64 = 222; var wat_b: i64 = 216
    var brg_r: i64 = 128; var brg_g: i64 = 86;  var brg_b: i64 = 56
    var rai_r: i64 = 178; var rai_g: i64 = 68;  var rai_b: i64 = 52
    var wil_r: i64 = 74;  var wil_g: i64 = 112; var wil_b: i64 = 92
    var sun_r: i64 = 204; var sun_g: i64 = 86;  var sun_b: i64 = 62

    if palette == 1 {
        // 青绿烟波
        sky_r = 234 - mist; sky_g = 238 - mist; sky_b = 226 - mist
        wat_r = 166; wat_g = 198; wat_b = 188
        brg_r = 92;  brg_g = 72;  brg_b = 54
        rai_r = 196; rai_g = 158; rai_b = 78
        wil_r = 52;  wil_g = 104; wil_b = 84
        sun_r = 216; sun_g = 178; sun_b = 88
    } else if palette == 2 {
        // 暮金秋桥
        sky_r = 236 - mist; sky_g = 202 - mist; sky_b = 148 - mist
        wat_r = 188; wat_g = 156; wat_b = 108
        brg_r = 88;  brg_g = 56;  brg_b = 36
        rai_r = 164; rai_g = 52;  rai_b = 40
        wil_r = 114; wil_g = 86;  wil_b = 46
        sun_r = 232; sun_g = 122; sun_b = 58
    } else if palette == 3 {
        // 月夜水乡
        sky_r = 28 + mist / 2; sky_g = 34 + mist / 2; sky_b = 46 + mist / 2
        wat_r = 22;  wat_g = 30;  wat_b = 42
        brg_r = 66;  brg_g = 58;  brg_b = 54
        rai_r = 212; rai_g = 174; rai_b = 86
        wil_r = 42;  wil_g = 64;  wil_b = 58
        sun_r = 246; sun_g = 240; sun_b = 216
    }

    var r: i64 = sky_r
    var g: i64 = sky_g
    var b: i64 = sky_b

    // Sun or full moon disc
    let sx: i64 = 52 + md * 48
    let sy: i64 = 32 + (md & 1) * 6
    let sdx = px - sx
    let sdy = py - sy
    if sdx * sdx + sdy * sdy <= 144 {
        r = sun_r; g = sun_g; b = sun_b
    }

    // Distant hazy pagoda/hill silhouette
    let hill_y = 88 + abs_i(((px * 2 + md * 27) % 100) - 50) / 3
    if py >= hill_y && py < 104 {
        r = (sky_r * 2 + wil_r) / 3
        g = (sky_g * 2 + wil_g) / 3
        b = (sky_b * 2 + wil_b) / 3
    }

    // River surface (y >= 104)
    if py >= 104 {
        let rip = ((px + py * 3 + md * 9) % 17) == 0
        if rip {
            r = (wat_r * 3 + sky_r) / 4
            g = (wat_g * 3 + sky_g) / 4
            b = (wat_b * 3 + sky_b) / 4
        } else {
            r = wat_r; g = wat_g; b = wat_b
        }
    }

    // Parabolic Song Rainbow Bridge spanning x in [28, 228]
    let dx = px - cx
    if abs_i(dx) <= 104 {
        let deck_y = 66 + (dx * dx) / 220
        let arch_bot = deck_y + 12
        // Reflected arch in river below y=104
        let refl_y = 208 - deck_y
        if py >= 104 && abs_i(py - refl_y) <= 5 && ((px + py) & 1) == 0 {
            r = (wat_r + brg_r) / 2
            g = (wat_g + brg_g) / 2
            b = (wat_b + brg_b) / 2
        }

        // Stone abutments at left/right banks
        if abs_i(dx) >= 78 && py >= deck_y && py <= 116 {
            r = brg_r - 16; g = brg_g - 14; b = brg_b - 12
        }

        // Main timber arch body
        if py >= deck_y && py <= arch_bot {
            r = brg_r; g = brg_g; b = brg_b
            // Timber rib joints along arch
            if ((dx + 120) % 14) == 0 {
                r = brg_r - 22; g = brg_g - 18; b = brg_b - 14
            }
        }

        // Vermilion balustrade rail & posts above deck
        if py >= deck_y - 8 && py < deck_y {
            if py == deck_y - 8 || py == deck_y - 4 || ((dx + 120) % 12 == 0) {
                r = rai_r; g = rai_g; b = rai_b
            }
        }
    }

    // Hanging weeping willow branches at top-left & top-right corners
    if (px < 46 || px > 210) && py < 92 {
        let sway = (py * py) / 420
        let branch = ((px + sway + md * 5) % 9) == 0
        let limit_y = if px < 46 { 86 - px } else { 86 - (w - px) }
        if branch && py <= limit_y + 18 {
            r = wil_r; g = wil_g; b = wil_b
        }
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
