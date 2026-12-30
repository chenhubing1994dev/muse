// grace/xuanji_grace_taiji.grace — 璇玑 · Grace 0.3.8 Wasm32 太极八卦流韵图腾引擎
// Pure fixed-point (Q10) Taiji + Bagua Song-craft medallion evaluator
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft styles: 0=宣纸松烟, 1=官窑天青, 2=朱砂宫印, 3=紫金星枢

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

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, style: i64, phase: i64) -> i64 {
    let half = if w < h { w / 2 } else { h / 2 }
    let dx0 = ((px - w / 2) * 1024) / half
    let dy0 = ((py - h / 2) * 1024) / half

    // 8 discrete Bagua rotation phases (cos, sin in Q10: 1024, 724, 0, -724, -1024)
    let p = phase & 7
    var cs: i64 = 1024
    var sn: i64 = 0
    if p == 1 { cs = 724; sn = 724 }
    else if p == 2 { cs = 0; sn = 1024 }
    else if p == 3 { cs = -724; sn = 724 }
    else if p == 4 { cs = -1024; sn = 0 }
    else if p == 5 { cs = -724; sn = -724 }
    else if p == 6 { cs = 0; sn = -1024 }
    else if p == 7 { cs = 724; sn = -724 }

    let rx = (dx0 * cs - dy0 * sn) / 1024
    let ry = (dx0 * sn + dy0 * cs) / 1024
    let r2 = rx * rx + ry * ry
    let r = isqrt(r2)

    // Subtle silk/paper weave texture hash
    let grain = (((px * 73 + py * 137 + (px ^ py) * 19) & 15) - 7)

    // Palette colors: bg, yin (dark), yang (light), gold/bezel
    var bg_r: i64 = 244; var bg_g: i64 = 239; var bg_b: i64 = 228
    var yn_r: i64 = 30;  var yn_g: i64 = 36;  var yn_b: i64 = 34
    var yg_r: i64 = 248; var yg_g: i64 = 244; var yg_b: i64 = 235
    var bz_r: i64 = 194; var bz_g: i64 = 160; var bz_b: i64 = 98

    if style == 1 {
        // 官窑天青
        bg_r = 236; bg_g = 243; bg_b = 239
        yn_r = 46;  yn_g = 86;  yn_b = 76
        yg_r = 232; yg_g = 241; yg_b = 236
        bz_r = 164; bz_g = 148; bz_b = 104
    } else if style == 2 {
        // 朱砂宫印
        bg_r = 246; bg_g = 238; bg_b = 226
        yn_r = 172; yn_g = 56;  yn_b = 44
        yg_r = 248; yg_g = 241; yg_b = 228
        bz_r = 201; bz_g = 165; bz_b = 98
    } else if style == 3 {
        // 紫金星枢
        bg_r = 20;  bg_g = 22;  bg_b = 28
        yn_r = 26;  yn_g = 30;  yn_b = 40
        yg_r = 216; yg_g = 182; yg_b = 112
        bz_r = 102; bz_g = 158; bz_b = 140
    }

    var cr: i64 = bg_r + grain
    var cg: i64 = bg_g + grain
    var cb: i64 = bg_b + grain

    // Radial directional light sheen for 3D jade/lacquer relief
    let light = (0 - dx0 - dy0) / 72

    if r <= 680 {
        // Core Taiji Yin-Yang disc (radius = 680, lobe radius = 340, eye radius = 92)
        let d_top2 = rx * rx + (ry + 340) * (ry + 340)
        let d_bot2 = rx * rx + (ry - 340) * (ry - 340)

        var is_yin = rx < 0
        if d_top2 <= 340 * 340 {
            is_yin = false
        }
        if d_bot2 <= 340 * 340 {
            is_yin = true
        }
        // Contrasting fish-eyes
        if d_top2 <= 92 * 92 {
            is_yin = true
        }
        if d_bot2 <= 92 * 92 {
            is_yin = false
        }

        if is_yin {
            cr = yn_r + light + grain / 2
            cg = yn_g + light + grain / 2
            cb = yn_b + light + grain / 2
        } else {
            cr = yg_r + light + grain / 2
            cg = yg_g + light + grain / 2
            cb = yg_b + light + grain / 2
        }
    } else if r <= 736 {
        // Inner carved brass/jade bezel ring
        let rim = 16 - abs_i(r - 708) / 2
        cr = bz_r + rim + light
        cg = bz_g + rim + light
        cb = bz_b + rim + light
    } else if r >= 780 && r <= 948 {
        // Outer Bagua 8-trigram band (3 concentric bars per octant)
        let ax = abs_i(dx0)
        let ay = abs_i(dy0)
        // Determine octant sector 0..7
        var oct: i64 = 0
        if ax * 2414 > ay * 1000 && ay * 2414 > ax * 1000 {
            // Diagonal octants (45 deg)
            if dx0 >= 0 && dy0 < 0 { oct = 1 }
            else if dx0 >= 0 && dy0 >= 0 { oct = 3 }
            else if dx0 < 0 && dy0 >= 0 { oct = 5 }
            else { oct = 7 }
        } else if ay >= ax {
            if dy0 < 0 { oct = 0 } else { oct = 4 }
        } else {
            if dx0 >= 0 { oct = 2 } else { oct = 6 }
        }

        // Tangential distance from octant center ray to carve clean bar width & yin gap
        var tang: i64 = 0
        if oct == 0 || oct == 4 { tang = ax }
        else if oct == 2 || oct == 6 { tang = ay }
        else { tang = (abs_i(ax - ay) * 724) / 1024 }

        // 3 radial bar tracks: track 0 (790..826), track 1 (844..880), track 2 (898..934)
        var track: i64 = -1
        if r >= 792 && r <= 824 { track = 0 }
        else if r >= 846 && r <= 878 { track = 1 }
        else if r >= 900 && r <= 932 { track = 2 }

        if track >= 0 && tang <= 220 {
            // Trigram bit pattern from octant (Xiantian Bagua bit encoding)
            let bits = (oct + (phase & 3)) & 7
            let is_solid = ((bits >> track) & 1) == 1
            let in_gap = (!is_solid) && (tang < 36)
            if !in_gap {
                cr = yn_r + light
                cg = yn_g + light
                cb = yn_b + light
            }
        }
    } else if r > 962 && r <= 992 {
        // Outer framing ring
        cr = bz_r + light / 2
        cg = bz_g + light / 2
        cb = bz_b + light / 2
    }

    let fr = clamp255(cr)
    let fg = clamp255(cg)
    let fb = clamp255(cb)
    // Pack as little-endian Uint32 RGBA (0xFF000000 | b<<16 | g<<8 | r)
    4278190080 + fb * 65536 + fg * 256 + fr
}
