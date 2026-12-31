// grace/xuanji_grace_sundial.grace — 璇玑 · Grace 0.3.8 Wasm32 汉唐赤道铜日晷引擎
// Pure fixed-point equatorial bronze/jade sundial with 12 Shichen ticks, gnomon pin & rotating solar shadow
// 4 ancient dial styles: 0=汉铜赤道, 1=白玉圭表, 2=青石古晷, 3=鎏金星盘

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
    let grain = (((px * 43 + py * 71 + (px ^ py) * 23) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 汉铜赤道 (Han antique bronze dial on warm ivory parchment)
    var bg_r: i64 = 244;   var bg_g: i64 = 238;   var bg_b: i64 = 225
    var dl_r: i64 = 164;   var dl_g: i64 = 132;   var dl_b: i64 = 82
    var rm_r: i64 = 208;   var rm_g: i64 = 172;   var rm_b: i64 = 98
    var tk_r: i64 = 74;    var tk_g: i64 = 56;    var tk_b: i64 = 38
    var gn_r: i64 = 224;   var gn_g: i64 = 188;   var gn_b: i64 = 104

    if palette == 1 {
        // 白玉圭表 (Hetian white jade dial on celadon silk)
        bg_r = 228; bg_g = 236; bg_b = 230
        dl_r = 236; dl_g = 234; dl_b = 222
        rm_r = 184; rm_g = 196; rm_b = 186
        tk_r = 64;  tk_g = 96;  tk_b = 84
        gn_r = 196; gn_g = 162; gn_b = 86
    } else if palette == 2 {
        // 青石古晷 (Bluestone courtyard sundial)
        bg_r = 238; bg_g = 235; bg_b = 228
        dl_r = 128; dl_g = 138; dl_b = 142
        rm_r = 96;  rm_g = 108; rm_b = 114
        tk_r = 46;  tk_g = 52;  tk_b = 58
        gn_r = 196; gn_g = 164; gn_b = 92
    } else if palette == 3 {
        // 鎏金星盘 (Gilded imperial astrolabe dial on obsidian sky)
        bg_r = 28;  bg_g = 34;  bg_b = 46
        dl_r = 56;  dl_g = 62;  dl_b = 76
        rm_r = 216; rm_g = 178; rm_b = 94
        tk_r = 232; tk_g = 198; tk_b = 112
        gn_r = 242; gn_g = 208; gn_b = 124
    }

    let cx = w / 2
    let cy = h / 2 - 4
    let dx = px - cx
    let dy = py - cy

    // Subtle vertical sky/parchment gradient
    var r: i64 = bg_r - (py / 12)
    var g: i64 = bg_g - (py / 14)
    var b: i64 = bg_b - (py / 16)

    // Pedestal base under dial (lower trapezoid)
    if py >= cy + 44 && py <= cy + 68 {
        let half_w = 24 + (py - (cy + 44)) * 2
        if abs_i(dx) <= half_w {
            let shade = 14 - abs_i(dx) / 4
            r = rm_r - 34 + shade
            g = rm_g - 32 + shade
            b = rm_b - 28 + shade
            if py == cy + 44 || py == cy + 68 || abs_i(dx) >= half_w - 2 {
                r = r - 24; g = g - 22; b = b - 18
            }
        }
    }

    // Elliptical foreshortening for tilted equatorial dial disc
    let ex = dx
    let ey = (dy * 10) / 8
    let r2 = ex * ex + ey * ey

    // Drop shadow behind dial disc
    let sdx = dx - 4
    let sdy = ((dy - 5) * 10) / 8
    let sr2 = sdx * sdx + sdy * sdy
    if sr2 <= 3721 && r2 > 3600 {
        r = r - 28; g = g - 26; b = b - 22
    }

    // Main circular equatorial sundial disc (radius ~60)
    if r2 <= 3600 {
        // Metallic/stone directional sheen
        let sheen = 18 - ((dx + dy) / 5)
        r = dl_r + sheen
        g = dl_g + sheen
        b = dl_b + sheen

        // Outer bronze rim & concentric time rings
        if r2 >= 3136 || (r2 >= 2116 && r2 <= 2304) || (r2 >= 784 && r2 <= 900) {
            r = rm_r + (sheen / 2)
            g = rm_g + (sheen / 2)
            b = rm_b + (sheen / 2)
            if r2 >= 3481 {
                r = r - 30; g = g - 28; b = b - 24
            }
        }

        // 12 Shichen radial ticks between inner and outer rings
        if r2 >= 961 && r2 <= 3025 {
            let ax = abs_i(ex)
            let ay = abs_i(ey)
            let on_cardinal = ax <= 1 || ay <= 1
            let on_30deg = abs_i(ax * 10 - ay * 17) <= 18 || abs_i(ay * 10 - ax * 17) <= 18
            if on_cardinal || on_30deg {
                r = tk_r; g = tk_g; b = tk_b
            }
        }

        // Cast gnomon shadow rotating by solar hour (md = 0..3)
        var sx_dir: i64 = -10; var sy_dir: i64 = -6
        if md == 1 { sx_dir = -2; sy_dir = -12 }
        else if md == 2 { sx_dir = 9; sy_dir = -7 }
        else if md == 3 { sx_dir = 11; sy_dir = 4 }

        let dot = ex * sx_dir + ey * sy_dir
        let cross = abs_i(ex * sy_dir - ey * sx_dir)
        if dot >= 0 && dot <= 580 && cross <= 28 + (dot / 24) {
            r = r - 52; g = g - 50; b = b - 44
        }

        // Central gnomon boss & upright bronze needle pointing north-up
        if r2 <= 64 {
            r = gn_r + 12; g = gn_g + 10; b = gn_b + 6
        }
    }

    // Upright gnomon needle extending upward from center
    if dx >= -2 && dx <= 2 && dy >= -36 && dy <= 2 {
        let n_shade = 16 - abs_i(dx) * 10
        r = gn_r + n_shade
        g = gn_g + n_shade
        b = gn_b + n_shade
    }

    // Vermilion seal chop (lower-left)
    if px >= 16 && px <= 28 && py >= h - 28 && py <= h - 16 {
        let border = px == 16 || px == 28 || py == h - 28 || py == h - 16
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
