// grace/xuanji_grace_lantern.grace — 璇玑 · Grace 0.3.8 Wasm32 宋韵六角宫灯引擎
// Pure fixed-point 256x160 RGBA Song-dynasty hexagonal palace lantern with radial glow, wood lattice, candle core & crimson tassel
// 4 Song lantern palettes: 0=上元朱灯, 1=青瓷月灯, 2=鎏金宫灯, 3=墨竹素灯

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
    let grain = (((px * 43 + py * 67 + (px ^ py) * 23) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 上元朱灯 (Vermilion silk lantern on deep indigo festival night)
    var bg_r: i64 = 20;   var bg_g: i64 = 24;   var bg_b: i64 = 38
    var sk_r: i64 = 216;  var sk_g: i64 = 78;   var sk_b: i64 = 52
    var gl_r: i64 = 252;  var gl_g: i64 = 212;  var gl_b: i64 = 128
    var wd_r: i64 = 74;   var wd_g: i64 = 46;   var wd_b: i64 = 34
    var ts_r: i64 = 192;  var ts_g: i64 = 48;   var ts_b: i64 = 44

    if palette == 1 {
        // 青瓷月灯 (Celadon moonlit lantern on ink twilight)
        bg_r = 18;  bg_g = 30;  bg_b = 34
        sk_r = 112; sk_g = 176; sk_b = 158
        gl_r = 228; gl_g = 246; gl_b = 226
        wd_r = 56;  wd_g = 62;  wd_b = 58
        ts_r = 176; ts_g = 64;  ts_b = 54
    } else if palette == 2 {
        // 鎏金宫灯 (Imperial amber-gold lantern on dark bronze)
        bg_r = 26;  bg_g = 22;  bg_b = 18
        sk_r = 228; sk_g = 174; sk_b = 76
        gl_r = 255; gl_g = 236; gl_b = 166
        wd_r = 86;  wd_g = 58;  wd_b = 28
        ts_r = 198; ts_g = 52;  ts_b = 42
    } else if palette == 3 {
        // 墨竹素灯 (Warm ivory rice-paper lantern on celadon dusk)
        bg_r = 46;  bg_g = 68;  bg_b = 64
        sk_r = 242; sk_g = 232; sk_b = 208
        gl_r = 255; gl_g = 244; gl_b = 212
        wd_r = 68;  wd_g = 54;  wd_b = 42
        ts_r = 184; ts_g = 58;  ts_b = 46
    }

    let cx = w / 2
    let cy = 74
    let dx = px - cx
    let dy = py - cy
    let adx = abs_i(dx)
    let dist2 = dx * dx + dy * dy

    // Ambient night sky + soft warm radial lantern halo
    var r: i64 = bg_r + (py / 18)
    var g: i64 = bg_g + (py / 20)
    var b: i64 = bg_b + (py / 22)

    if dist2 < 6400 {
        let halo = (6400 - dist2) / 96
        r = r + (gl_r * halo) / 256
        g = g + (gl_g * halo) / 256
        b = b + (gl_b * halo) / 256
    }

    // Subtle distant firefly/star specks in upper sky
    if py < 68 && adx > 46 && (((px * 73 + py * 97 + md * 31) & 255) == 7) {
        r = r + 90; g = g + 82; b = b + 56
    }

    // Suspension cord & brass ring (y: 0..24)
    if py <= 22 && adx <= 1 {
        r = 198; g = 166; b = 96
    }
    let rng_d = dx * dx + (py - 20) * (py - 20)
    if rng_d >= 16 && rng_d <= 36 {
        r = 216; g = 182; b = 104
    }

    // Top carved sandalwood & brass palace roof cap (y: 24..38)
    if py >= 24 && py <= 38 {
        let cap_hw = 10 + ((py - 24) * 32) / 14
        if adx <= cap_hw {
            let shade = 20 - (adx * 28) / (cap_hw + 1)
            r = wd_r + shade; g = wd_g + shade; b = wd_b + shade
            if py == 37 || py == 38 || py == 25 {
                r = 208; g = 172; b = 94
            }
        }
    }

    // Hexagonal translucent silk body (y: 39..108)
    if py >= 39 && py <= 108 {
        // Gentle barrel taper at top & bottom of hexagonal frame
        let t_off = abs_i(py - 74)
        let body_hw = 40 - (t_off * t_off) / 180
        if adx <= body_hw {
            let inner_rib = (body_hw * 48) / 100
            let is_outer_rib = adx >= body_hw - 2
            let is_mid_rib = abs_i(adx - inner_rib) <= 1
            let is_horiz_bar = py == 40 || py == 107 || py == 54 || py == 94

            if is_outer_rib || is_mid_rib || is_horiz_bar {
                // Carved wood & brass frame ribs
                r = wd_r + 14; g = wd_g + 10; b = wd_b + 6
                if is_outer_rib && adx == body_hw {
                    r = 196; g = 160; b = 88
                }
            } else {
                // Translucent silk panel: center face brighter than angled side faces
                let face_dim = if adx > inner_rib { 26 } else { 0 }
                let core_d2 = dx * dx + (py - 74) * (py - 74)
                let core_boost = if core_d2 < 900 { (900 - core_d2) / 14 } else { 0 }
                r = sk_r - face_dim + core_boost + grain
                g = sk_g - face_dim + (core_boost * 85) / 100 + grain
                b = sk_b - face_dim + (core_boost * 60) / 100 + grain

                // Inner warm candle flame glow at center
                if core_d2 < 144 {
                    r = gl_r; g = gl_g; b = gl_b
                }

                // Delicate inner lattice fretwork in top/bottom bands (y: 41..53 or 95..106)
                if py < 54 || py > 94 {
                    if ((px + py) & 7) == 0 || ((px - py) & 7) == 0 {
                        r = (r + wd_r) / 2
                        g = (g + wd_g) / 2
                        b = (b + wd_b) / 2
                    }
                }
            }
        }
    }

    // Bottom carved lotus pedestal (y: 109..120)
    if py >= 109 && py <= 120 {
        let base_hw = 34 - ((py - 109) * 20) / 11
        if adx <= base_hw {
            let shade2 = 16 - (adx * 24) / (base_hw + 1)
            r = wd_r + shade2; g = wd_g + shade2; b = wd_b + shade2
            if py == 109 || py == 119 {
                r = 204; g = 168; b = 92
            }
        }
    }

    // Jade pendant bead & swaying crimson silk tassel (y: 121..154)
    let sway = (md - 1) * 2
    if py >= 121 && py <= 127 {
        let bd = (dx - sway / 2) * (dx - sway / 2) + (py - 124) * (py - 124)
        if bd <= 16 {
            r = 114; g = 178; b = 152
            if bd <= 4 { r = 186; g = 228; b = 208 }
        }
    }
    if py >= 128 && py <= 154 {
        let ty = py - 128
        let tcx = cx + (sway * ty) / 14
        let tdx = abs_i(px - tcx)
        let tw = 2 + (ty / 6)
        if tdx <= tw {
            let strand = (((px * 3 + py) & 3) - 1) * 10
            r = ts_r + strand; g = ts_g + strand / 2; b = ts_b + strand / 2
            if py <= 130 {
                r = 216; g = 178; b = 92
            }
        }
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
