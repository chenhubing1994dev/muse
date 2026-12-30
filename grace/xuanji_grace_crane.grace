// grace/xuanji_grace_crane.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代丹顶仙鹤图引擎
// Pure fixed-point red-crowned crane (丹顶鹤), misty crimson sun, pond line & vermilion chop
// Pairs with xuanji_grace_pine.wasm for classic Song 松鹤延年 motif (40th polyglot module!)
// 4 Song-craft palettes: 0=宣纸丹顶, 1=墨韵松鹤, 2=金箔御鹤, 3=青绿仙鹤

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn abs_i(v: i64) -> i64 {
    if v < 0 { return 0 - v }
    v
}

fn isqrt(n: i64) -> i64 {
    if n <= 0 { return 0 }
    var x: i64 = n
    var y: i64 = (x + 1) / 2
    while y < x {
        x = y
        y = (x + n / x) / 2
    }
    x
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, pose: i64) -> i64 {
    let grain = (((px * 47 + py * 83 + (px ^ py) * 19) & 15) - 7) / 2
    let mist = (py * 20) / h
    let ps = pose & 3
    let head_dx = (ps - 1) * 4

    // Default palette 0: 宣纸丹顶
    var bg_r: i64 = 246 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 228 - mist
    var sun_r: i64 = 198; var sun_g: i64 = 96;  var sun_b: i64 = 78
    var wt_r: i64 = 250;  var wt_g: i64 = 248;  var wt_b: i64 = 242
    var bk_r: i64 = 38;   var bk_g: i64 = 40;   var bk_b: i64 = 42
    var cr_r: i64 = 186;  var cr_g: i64 = 56;   var cr_b: i64 = 44
    var gd_r: i64 = 196;  var gd_g: i64 = 158;  var gd_b: i64 = 76
    var wd_r: i64 = 196;  var wd_g: i64 = 204;  var wd_b: i64 = 198

    if palette == 1 {
        // 墨韵松鹤
        bg_r = 236 - mist; bg_g = 236 - mist; bg_b = 232 - mist
        sun_r = 188; sun_g = 188; sun_b = 182
        wt_r = 248; wt_g = 248; wt_b = 244
        bk_r = 30;  bk_g = 32;  bk_b = 32
        cr_r = 172; cr_g = 52;  cr_b = 42
        gd_r = 148; gd_g = 128; gd_b = 88
        wd_r = 178; wd_g = 182; wd_b = 178
    } else if palette == 2 {
        // 金箔御鹤
        bg_r = 26;  bg_g = 24;  bg_b = 28
        sun_r = 212; sun_g = 172; sun_b = 84
        wt_r = 242; wt_g = 234; wt_b = 214
        bk_r = 44;  bk_g = 38;  bk_b = 34
        cr_r = 194; cr_g = 64;  cr_b = 48
        gd_r = 232; gd_g = 196; gd_b = 98
        wd_r = 56;  wd_g = 52;  wd_b = 48
    } else if palette == 3 {
        // 青绿仙鹤
        bg_r = 228 - mist; bg_g = 236 - mist; bg_b = 230 - mist
        sun_r = 196; sun_g = 152; sun_b = 76
        wt_r = 248; wt_g = 250; wt_b = 246
        bk_r = 36;  bk_g = 52;  bk_b = 48
        cr_r = 182; cr_g = 66;  cr_b = 52
        gd_r = 188; gd_g = 154; gd_b = 78
        wd_r = 114; wd_g = 148; wd_b = 136
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Misty sun disc behind the crane
    let sdx = px - 166
    let sdy = py - 52
    if sdx * sdx + sdy * sdy <= 26 * 26 {
        r = sun_r; g = sun_g; b = sun_b
    }

    // Calm pond water band & subtle ripple line
    if py >= 128 {
        r = wd_r; g = wd_g; b = wd_b
        let rpl = (px + py * 3 + ps * 7) % 28
        if (py == 134 || py == 142 || py == 150) && rpl < 10 {
            r = wt_r; g = wt_g; b = wt_b
        }
    }

    // Slender wading legs (one standing straight, one slightly bent)
    let leg1 = py >= 98 && py <= 132 && abs_i(px - 122) <= 1
    let knee_x = 132 + (if py < 114 { (py - 98) / 2 } else { (130 - py) / 3 })
    let leg2 = py >= 98 && py <= 128 && abs_i(px - knee_x) <= 1
    if leg1 || leg2 {
        r = bk_r; g = bk_g; b = bk_b
    }

    // Oval ivory crane body
    let bdx = px - 124
    let bdy = (py - 90) * 18 / 10
    if bdx * bdx + bdy * bdy <= 28 * 28 {
        r = wt_r; g = wt_g; b = wt_b
    }

    // Ink-black trailing tail feathers & wing edge
    let tdx = px - 94
    let tdy = py - 96
    if tdx >= -18 && tdx <= 12 && tdy >= -8 && tdy <= 14 {
        if abs_i(tdy - tdx / 2) <= 8 && (tdx + tdy) < 10 {
            r = bk_r; g = bk_g; b = bk_b
        }
    }

    // Graceful S-curved neck
    if py >= 44 && py <= 86 {
        let t = (86 - py) * 10 / 42
        let neck_x = 142 + head_dx * t / 10 + (if t > 5 { (t - 5) } else { 0 - (5 - t) / 2 })
        if abs_i(px - neck_x) <= 3 {
            // Black throat patch on upper neck
            if py < 62 && px >= neck_x {
                r = bk_r; g = bk_g; b = bk_b
            } else {
                r = wt_r; g = wt_g; b = wt_b
            }
        }
    }

    // Head, crimson crown (丹顶) & golden slender beak
    let hx = 146 + head_dx
    let hy = 42
    let hdx = px - hx
    let hdy = py - hy
    if hdx * hdx + hdy * hdy <= 64 {
        r = wt_r; g = wt_g; b = wt_b
        if hdy < -2 && abs_i(hdx) <= 5 {
            r = cr_r; g = cr_g; b = cr_b
        }
        // Ink eye dot
        if hdx == 2 && hdy == 0 {
            r = bk_r; g = bk_g; b = bk_b
        }
    }
    // Golden beak pointing right
    if px >= hx + 7 && px <= hx + 24 {
        let b_half = (hx + 24 - px) * 2 / 14
        if abs_i(py - (hy + 1)) <= b_half {
            r = gd_r; g = gd_g; b = gd_b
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
