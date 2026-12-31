// grace/xuanji_grace_pendant.grace — 璇玑 · Grace 0.3.8 Wasm32 平安玉佩引擎
// Pure fixed-point carved Song jade pendant with braided silk cord, gold bead & hanging tassel
// 4 Song-craft palettes: 0=和田羊脂, 1=龙泉青玉, 2=蜜蜡黄玉, 3=墨玉玄佩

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
    let grain = (((px * 33 + py * 57 + (px ^ py) * 21) & 15) - 7) / 2
    let md = mood & 3
    let mist = (py * 18) / h
    let cx = w / 2

    // Default palette 0: 和田羊脂
    var bg_r: i64 = 240 - mist / 2; var bg_g: i64 = 236 - mist / 2; var bg_b: i64 = 226 - mist / 2
    var jd_r: i64 = 236; var jd_g: i64 = 232; var jd_b: i64 = 218
    var je_r: i64 = 188; var je_g: i64 = 184; var je_b: i64 = 166
    var cd_r: i64 = 166; var cd_g: i64 = 56;  var cd_b: i64 = 46
    var gd_r: i64 = 218; var gd_g: i64 = 180; var gd_b: i64 = 96

    if palette == 1 {
        // 龙泉青玉
        bg_r = 232; bg_g = 234; bg_b = 224
        jd_r = 122; jd_g = 168; jd_b = 148
        je_r = 68;  je_g = 108; je_b = 92
        cd_r = 178; cd_g = 64;  cd_b = 50
        gd_r = 224; gd_g = 188; gd_b = 98
    } else if palette == 2 {
        // 蜜蜡黄玉
        bg_r = 34;  bg_g = 28;  bg_b = 24
        jd_r = 224; jd_g = 178; jd_b = 88
        je_r = 158; je_g = 114; je_b = 46
        cd_r = 162; cd_g = 48;  cd_b = 38
        gd_r = 244; gd_g = 214; gd_b = 126
    } else if palette == 3 {
        // 墨玉玄佩
        bg_r = 226; bg_g = 224; bg_b = 216
        jd_r = 56;  jd_g = 64;  jd_b = 62
        je_r = 30;  je_g = 34;  je_b = 34
        cd_r = 182; cd_g = 66;  cd_b = 52
        gd_r = 222; gd_g = 184; gd_b = 94
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Upper braided silk cord (佩绳) from y=0 to y=42
    if py < 44 && abs_i(px - cx) <= 2 {
        r = cd_r; g = cd_g; b = cd_b
    }
    // Knot diamond (如意结) around y=34
    let kdy = abs_i(py - 34)
    let kdx = abs_i(px - cx)
    if kdy + kdx <= 9 && kdy + kdx >= 4 {
        r = cd_r; g = cd_g; b = cd_b
    }
    // Gold bead above pendant (金珠)
    let bdy = py - 42
    if kdx * kdx + bdy * bdy <= 20 {
        r = gd_r; g = gd_g; b = gd_b
    }

    // Main circular jade disc (平安扣 / 玉佩) centered at (128, 84)
    let dy = py - 84
    let dx = px - cx
    let r2 = dx * dx + dy * dy
    let outer_r2 = 1369 // r=37
    let inner_r2 = 225  // r=15

    if r2 <= outer_r2 && r2 >= inner_r2 {
        // Soft radial bevel + directional warm sheen
        let sheen = 18 - ((dx + dy + 28) * (dx + dy + 28)) / 240
        r = jd_r + sheen
        g = jd_g + sheen
        b = jd_b + sheen

        // Carved cloud-scroll ring groove (云雷纹线)
        if (r2 >= 1089 && r2 <= 1225) || (r2 >= 324 && r2 <= 400) {
            r = je_r; g = je_g; b = je_b
        } else if r2 >= 576 && r2 <= 841 {
            // Subtle auspicious dot/scroll embossing rotated by mood
            let pat = ((abs_i(dx) + abs_i(dy) + md * 7) % 14)
            if pat < 3 {
                r = je_r + 12; g = je_g + 12; b = je_b + 10
            }
        }
    }

    // Gold clasp & lower bead at (128, 121)
    let ldy = py - 121
    if kdx * kdx + ldy * ldy <= 22 {
        r = gd_r; g = gd_g; b = gd_b
    }

    // Hanging silk tassel (流苏) from y=126 to y=156
    if py >= 126 && py <= 156 {
        let spread = 3 + (py - 126) / 6
        if kdx <= spread {
            let strand = ((px + md * 2) % 3) != 0
            if strand || py < 132 {
                r = cd_r; g = cd_g; b = cd_b
            }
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
