// grace/xuanji_grace_pavilion.grace — 璇玑 · Grace 0.3.8 Wasm32 宋韵湖心亭引擎 (24台Grace Wasm32)
// Pure fixed-point 256x160 RGBA Song-dynasty lakeside double-eave pavilion with distant hills & water reflection
// 4 Song palettes: 0=西湖烟雨, 1=秋亭晚照, 2=雪霁寒亭, 3=月夜水亭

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
    let grain = (((px * 41 + py * 67 + (px ^ py) * 17) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 西湖烟雨 (Celadon mist over West Lake)
    var sk_r: i64 = 224;  var sk_g: i64 = 234;  var sk_b: i64 = 226
    var mt_r: i64 = 116;  var mt_g: i64 = 148;  var mt_b: i64 = 136
    var rf_r: i64 = 52;   var rf_g: i64 = 68;   var rf_b: i64 = 66
    var pl_r: i64 = 176;  var pl_g: i64 = 56;   var pl_b: i64 = 44
    var wt_r: i64 = 148;  var wt_g: i64 = 178;  var wt_b: i64 = 168

    if palette == 1 {
        // 秋亭晚照 (Warm amber sunset glow)
        sk_r = 242; sk_g = 212; sk_b = 172
        mt_r = 146; mt_g = 108; mt_b = 92
        rf_r = 64;  rf_g = 50;  rf_b = 46
        pl_r = 186; pl_g = 58;  pl_b = 42
        wt_r = 182; wt_g = 152; wt_b = 128
    } else if palette == 2 {
        // 雪霁寒亭 (Ivory winter snow on slate eaves)
        sk_r = 238; sk_g = 240; sk_b = 242
        mt_r = 168; mt_g = 176; mt_b = 182
        rf_r = 236; rf_g = 240; rf_b = 244
        pl_r = 168; pl_g = 52;  pl_b = 46
        wt_r = 182; wt_g = 194; wt_b = 198
    } else if palette == 3 {
        // 月夜水亭 (Indigo moonlit night with lantern glow)
        sk_r = 24;  sk_g = 36;  sk_b = 54
        mt_r = 36;  mt_g = 54;  mt_b = 72
        rf_r = 32;  rf_g = 44;  rf_b = 58
        pl_r = 172; pl_g = 62;  pl_b = 48
        wt_r = 32;  wt_g = 50;  wt_b = 68
    }

    let cx = w / 2
    let horizon = 112
    let dx = px - cx
    let adx = abs_i(dx)

    // Sky gradient above horizon, water below
    var r: i64 = sk_r - (py / 5) + grain
    var g: i64 = sk_g - (py / 6) + grain
    var b: i64 = sk_b - (py / 7) + grain

    // Moon / sun disc in upper-right sky
    let mx = px - (196 + (md - 1) * 10)
    let my = py - 32
    if mx * mx + my * my <= 121 {
        if palette == 3 {
            r = 246; g = 238; b = 198
        } else {
            r = 228; g = 96; b = 72
        }
    }

    // Distant rolling ink mountains (above horizon)
    if py < horizon {
        let m1 = 76 + ((px - 52) * (px - 52)) / 240 + (md * 3)
        let m2 = 82 + ((px - 208) * (px - 208)) / 280
        if py >= m1 || py >= m2 {
            let mist = (horizon - py) / 2
            r = mt_r + mist / 2 + grain
            g = mt_g + mist / 2 + grain
            b = mt_b + mist / 2 + grain
        }
    } else {
        // Calm lake water with gentle horizontal ripples
        let wy = py - horizon
        let rip = (((py * 3 + (px / 6) + md * 5) & 7) - 3) * 3
        r = wt_r - wy / 2 + rip + grain
        g = wt_g - wy / 2 + rip + grain
        b = wt_b - wy / 2 + rip + grain
    }

    // Stone island terrace at horizon (y: 104..114, x: cx-62..cx+62)
    if py >= 104 && py <= 114 && adx <= 62 - (114 - py) / 2 {
        let st = 14 - (py - 104) * 2
        r = 148 + st + grain; g = 144 + st + grain; b = 134 + st + grain
        if py == 104 { r = 194; g = 188; b = 172 }
    }

    // Pavilion body (y: 78..104): 4 vermilion lacquer pillars + horizontal balustrade railing
    if py >= 78 && py <= 104 && adx <= 42 {
        // Inner warm lantern/interior backdrop
        if adx <= 36 {
            if palette == 3 {
                r = 228; g = 176; b = 88
            } else {
                r = (r * 3 + 64) / 4; g = (g * 3 + 58) / 4; b = (b * 3 + 52) / 4
            }
        }
        // 4 pillars at adx = 14 and adx = 38
        if abs_i(adx - 14) <= 2 || abs_i(adx - 38) <= 2 {
            r = pl_r; g = pl_g; b = pl_b
        }
        // Horizontal carved railing (y: 94..103)
        if py == 94 || py == 103 || (py > 94 && (adx % 6) == 0) {
            r = pl_r + 16; g = pl_g + 12; b = pl_b + 8
        }
    }

    // Lower flying-eave roof tier (y: 62..78) with upturned eaves
    if py >= 62 && py <= 78 {
        let ry = py - 62
        let hw = 26 + (ry * 32) / 16
        let upturn = if adx > hw - 10 { (adx - (hw - 10)) / 3 } else { 0 }
        if adx <= hw && py <= 78 - upturn {
            let tile = if (adx % 5) == 0 { -14 } else { 6 }
            r = rf_r + tile + grain; g = rf_g + tile + grain; b = rf_b + tile + grain
            if py == 77 - upturn { r = 204; g = 168; b = 92 }
        }
    }

    // Upper pyramidal flying-eave roof tier (y: 34..60)
    if py >= 34 && py <= 60 {
        let ry2 = py - 34
        let hw2 = 4 + (ry2 * 40) / 26
        let upturn2 = if adx > hw2 - 9 { (adx - (hw2 - 9)) / 3 } else { 0 }
        if adx <= hw2 && py <= 60 - upturn2 {
            let tile2 = if (adx % 5) == 0 { -14 } else { 8 }
            r = rf_r + tile2 + grain; g = rf_g + tile2 + grain; b = rf_b + tile2 + grain
            if py == 59 - upturn2 { r = 216; g = 180; b = 96 }
        }
    }

    // Gilded lotus roof finial spire (y: 22..34)
    if py >= 22 && py <= 34 && adx <= 2 {
        r = 228; g = 190; b = 94
    }

    // Mirrored soft pavilion reflection in lake water (y: 115..154)
    if py >= 115 && py <= 154 {
        let ry_ref = py - 115
        let rw = 52 - (ry_ref * 38) / 40
        let wave_j = ((py * 7 + md * 3) & 3) - 1
        if abs_i(dx + wave_j) <= rw && ((py & 1) == 0) {
            r = (r * 2 + rf_r) / 3
            g = (g * 2 + rf_g) / 3
            b = (b * 2 + rf_b) / 3
            if ry_ref < 14 && (abs_i(adx - 14) <= 3 || abs_i(adx - 38) <= 3) {
                r = (r + pl_r) / 2; g = (g + pl_g) / 2; b = (b + pl_b) / 2
            }
        }
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
