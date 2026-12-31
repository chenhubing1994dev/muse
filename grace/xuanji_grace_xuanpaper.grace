// grace/xuanji_grace_xuanpaper.grace — 璇玑 · Grace 0.3.8 Wasm32 澄心堂泥金宣纸花笺引擎
// Pure fixed-point Song Chengxintang xuan paper letter sheet with ruled ink columns, watermark & brass paperweight
// 4 Song stationery sheets: 0=澄心玉版, 1=泥金乌丝, 2=薛涛松花, 3=碧玉冰纹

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
    let fiber = if ((px * 13 + py * 3) & 31) == 0 { -5 } else { 0 }
    let md = mood & 3

    // Default palette 0: 澄心玉版 (Ivory Chengxintang paper with vermilion ruled lines)
    var desk_r: i64 = 74;  var desk_g: i64 = 52;  var desk_b: i64 = 38
    var pp_r: i64 = 248;   var pp_g: i64 = 243;   var pp_b: i64 = 230
    var ln_r: i64 = 186;   var ln_g: i64 = 76;    var ln_b: i64 = 62
    var wm_r: i64 = 232;   var wm_g: i64 = 224;   var wm_b: i64 = 206
    var br_r: i64 = 212;   var br_g: i64 = 174;   var br_b: i64 = 88

    if palette == 1 {
        // 泥金乌丝 (Gold-flecked antique paper with dark charcoal ruled columns)
        pp_r = 238; pp_g = 226; pp_b = 196
        ln_r = 68;  ln_g = 62;  ln_b = 54
        wm_r = 218; wm_g = 194; wm_b = 136
        br_r = 184; br_g = 148; br_b = 72
    } else if palette == 2 {
        // 薛涛松花 (Xue Tao rose-blush stationery)
        pp_r = 244; pp_g = 226; pp_b = 218
        ln_r = 166; ln_g = 64;  ln_b = 58
        wm_r = 228; wm_g = 204; wm_b = 194
        br_r = 218; br_g = 182; br_b = 96
    } else if palette == 3 {
        // 碧玉冰纹 (Celadon jade stationery)
        pp_r = 224; pp_g = 236; pp_b = 228
        ln_r = 62;  ln_g = 104; ln_b = 88
        wm_r = 202; wm_g = 220; wm_b = 208
        br_r = 208; br_g = 176; br_b = 94
    }

    var r: i64 = desk_r
    var g: i64 = desk_g
    var b: i64 = desk_b

    // Xuan paper sheet bounds: x in [18, 238], y in [14, 146]
    let on_paper = px >= 18 && px <= 238 && py >= 14 && py <= 146
    // Soft sheet shadow on rosewood desk
    if px >= 22 && px <= 243 && py >= 18 && py <= 151 && !on_paper {
        r = desk_r - 22; g = desk_g - 18; b = desk_b - 14
    }

    if on_paper {
        r = pp_r + fiber; g = pp_g + fiber; b = pp_b + fiber

        // Subtle gold leaf flecks on palette 1 or mood >= 2
        if (palette == 1 || md >= 2) && ((px * 71 + py * 113 + md * 29) & 127) == 5 {
            r = br_r; g = br_g; b = br_b
        }

        // Faint floral/cloud watermark motif in lower-right area
        let wdx = px - (182 - md * 12)
        let wdy = py - 96
        let wr2 = wdx * wdx + wdy * wdy
        if (wr2 >= 256 && wr2 <= 400) || (wr2 >= 784 && wr2 <= 961) {
            r = wm_r; g = wm_g; b = wm_b
        }
        let wdx2 = px - (154 - md * 10)
        let wdy2 = py - 112
        let wr2b = wdx2 * wdx2 + wdy2 * wdy2
        if wr2b >= 144 && wr2b <= 256 {
            r = wm_r; g = wm_g; b = wm_b
        }

        // Classical double outer border (乌丝栏 / 朱丝栏)
        let in_box = px >= 28 && px <= 228 && py >= 22 && py <= 138
        if in_box {
            let outer_b = px == 28 || px == 228 || py == 22 || py == 138
            let inner_b = (px >= 31 && px <= 225 && py >= 25 && py <= 135) && (px == 31 || px == 225 || py == 25 || py == 135)
            // Vertical classical writing columns (every 24px)
            let col_line = (px > 32 && px < 224 && py > 25 && py < 135) && (((px - 31) % 24) == 0)
            // Center fish-tail fold mark (鱼尾)
            let fishtail = (px >= 123 && px <= 131) && (py == 40 || py == 41 || py == 120 || py == 121)
            if outer_b || inner_b || col_line || fishtail {
                r = ln_r; g = ln_g; b = ln_b
            }
        }

        // Engraved brass paperweight bar (铜镇尺) resting on upper edge x in [62, 194], y in [28, 38]
        if px >= 62 && px <= 194 && py >= 28 && py <= 38 {
            let shade = 18 - abs_i(py - 32) * 5
            r = br_r + shade; g = br_g + shade; b = br_b + shade
            if px == 64 || px == 192 || py == 28 || py == 38 {
                r = br_r - 36; g = br_g - 32; b = br_b - 24
            }
        } else if px >= 65 && px <= 197 && py >= 39 && py <= 41 {
            // Soft shadow under brass paperweight
            r = r - 24; g = g - 24; b = b - 20
        }
    }

    // Vermilion seal chop (lower-left inside paper margin)
    if px >= 36 && px <= 48 && py >= 118 && py <= 130 {
        let border = px == 36 || px == 48 || py == 118 || py == 130
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
