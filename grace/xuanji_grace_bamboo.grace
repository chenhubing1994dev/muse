// grace/xuanji_grace_bamboo.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代墨竹清影直绘引擎
// Pure fixed-point Song-dynasty ink bamboo culms, segmented nodes & angled bamboo leaves
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=宣纸墨竹, 1=青绿翠竹, 2=金箔夜竹, 3=朱砂红竹

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn abs_i(v: i64) -> i64 {
    if v < 0 { return 0 - v }
    v
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, breeze: i64) -> i64 {
    // Wind tilt factor from breeze 0..3
    let tilt = (breeze & 3) * 14 + 8
    // Gentle Xuan paper grain & top-down ambient mist
    let grain = (((px * 43 + py * 97 + (px ^ py) * 19) & 15) - 7) / 2
    let mist = (py * 18) / h

    // Palette setup: bg (paper), main (bamboo ink/pigment), node (highlight/dark), shadow (back stalk)
    var bg_r: i64 = 245 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 228 - mist
    var mk_r: i64 = 32;  var mk_g: i64 = 36;  var mk_b: i64 = 34
    var sh_r: i64 = 166; var sh_g: i64 = 168; var sh_b: i64 = 160
    var nd_r: i64 = 18;  var nd_g: i64 = 20;  var nd_b: i64 = 18

    if palette == 1 {
        // 青绿翠竹
        bg_r = 240 - mist; bg_g = 243 - mist; bg_b = 234 - mist
        mk_r = 52;  mk_g = 102; mk_b = 84
        sh_r = 148; sh_g = 178; sh_b = 164
        nd_r = 34;  nd_g = 68;  nd_b = 56
    } else if palette == 2 {
        // 金箔夜竹
        bg_r = 24;  bg_g = 28;  bg_b = 34
        mk_r = 208; mk_g = 176; mk_b = 108
        sh_r = 76;  sh_g = 70;  sh_b = 56
        nd_r = 242; nd_g = 216; nd_b = 148
    } else if palette == 3 {
        // 朱砂红竹
        bg_r = 246 - mist; bg_g = 238 - mist; bg_b = 224 - mist
        mk_r = 168; mk_g = 56;  mk_b = 44
        sh_r = 212; sh_g = 148; sh_b = 132
        nd_r = 124; nd_g = 36;  nd_b = 28
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // 1. Background faint bamboo stalk (depth layer)
    let sx_bg = (w * 38) / 100 + ((h - py) * (tilt - 4)) / h
    let d_bg = abs_i(px - sx_bg)
    if d_bg <= 4 {
        r = sh_r; g = sh_g; b = sh_b
    } else {
        // Background soft leaves
        let ly_b = (py + (px * 2) / 5) % 44
        let lx_b = abs_i(px - sx_bg)
        if lx_b > 6 && lx_b < 54 && ly_b < 7 - (lx_b / 10) {
            r = sh_r; g = sh_g; b = sh_b
        }
    }

    // 2. Primary foreground bamboo culm with slight S-curve sway
    let sway = (((h - py) * (h - py)) * tilt) / (h * h * 2)
    let sx_fg = (w * 62) / 100 - sway
    let d_fg = abs_i(px - sx_fg)
    let seg_y = (py + 12) % 42
    let is_node = seg_y < 3

    if (is_node && d_fg <= 9) || (!is_node && d_fg <= 6) {
        if is_node {
            r = nd_r; g = nd_g; b = nd_b
        } else {
            // Cylindrical ink wash sheen across stalk width
            let shade = (px - sx_fg + 6) * 4
            r = mk_r + shade
            g = mk_g + shade
            b = mk_b + shade
        }
    }

    // 3. Sharp calligraphic bamboo leaves radiating near nodes
    var idx: i64 = 0
    while idx < 3 {
        let ny = idx * 42 + 30
        let dy = py - ny
        // Left-sweeping lance leaf
        let dx_l = sx_fg - px
        if dx_l > 4 && dx_l < 62 {
            let cy_l = (dx_l * (22 + idx * 7)) / 62 + ((breeze & 3) * 2)
            let half_w = 5 - abs_i(dx_l - 26) / 7
            if half_w > 0 && abs_i(dy - cy_l) <= half_w {
                r = mk_r; g = mk_g; b = mk_b
            }
        }
        // Right-sweeping upward lance leaf
        let dx_r = px - sx_fg
        if dx_r > 4 && dx_r < 56 {
            let cy_r = 0 - (dx_r * (18 + idx * 5)) / 56 + ((breeze & 3) * 3)
            let half_w2 = 4 - abs_i(dx_r - 24) / 7
            if half_w2 > 0 && abs_i(dy - cy_r) <= half_w2 {
                r = nd_r; g = nd_g; b = nd_b
            }
        }
        idx = idx + 1
    }

    // Subtle vermilion artist chop seal in lower-left corner on ink/celadon modes
    if px >= 16 && px <= 28 && py >= h - 30 && py <= h - 18 && palette != 3 {
        let border = px == 16 || px == 28 || py == h - 30 || py == h - 18
        if border || ((px + py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    4278190080 + fb * 65536 + fg * 256 + fr
}
