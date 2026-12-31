// grace/xuanji_grace_screen.grace — 璇玑 · Grace 0.3.8 Wasm32 四折山水屏风引擎
// Pure fixed-point 4-panel Song folding screen, lacquered frames, brass hinges, layered misty peaks & lone sailboat
// 4 Song-craft palettes: 0=宣纸素屏, 1=青绿江山, 2=金箔暮屏, 3=漆黑鎏金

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
    let grain = (((px * 31 + py * 59 + (px ^ py) * 19) & 15) - 7) / 2
    let md = mood & 3
    let mist = (py * 22) / h

    // Default palette 0: 宣纸素屏
    var wall_r: i64 = 232; var wall_g: i64 = 226; var wall_b: i64 = 214
    var bg_r: i64 = 246 - mist; var bg_g: i64 = 242 - mist; var bg_b: i64 = 232 - mist
    var fr_r: i64 = 74;  var fr_g: i64 = 52;  var fr_b: i64 = 38
    var gd_r: i64 = 214; var gd_g: i64 = 178; var gd_b: i64 = 96
    var m1_r: i64 = 176; var m1_g: i64 = 186; var m1_b: i64 = 180
    var m2_r: i64 = 96;  var m2_g: i64 = 122; var m2_b: i64 = 114
    var m3_r: i64 = 52;  var m3_g: i64 = 72;  var m3_b: i64 = 66
    var wt_r: i64 = 224; var wt_g: i64 = 228; var wt_b: i64 = 222

    if palette == 1 {
        // 青绿江山
        wall_r = 218; wall_g = 220; wall_b = 208
        bg_r = 236 - mist; bg_g = 234 - mist; bg_b = 216 - mist
        fr_r = 54;  fr_g = 42;  fr_b = 34
        gd_r = 208; gd_g = 174; gd_b = 88
        m1_r = 98;  m1_g = 148; m1_b = 132
        m2_r = 56;  m2_g = 112; m2_b = 98
        m3_r = 38;  m3_g = 76;  m3_b = 70
        wt_r = 186; wt_g = 208; wt_b = 198
    } else if palette == 2 {
        // 金箔暮屏
        wall_r = 34;  wall_g = 28;  wall_b = 24
        bg_r = 218 - mist * 2; bg_g = 186 - mist * 2; bg_b = 112 - mist
        fr_r = 46;  fr_g = 32;  fr_b = 24
        gd_r = 236; gd_g = 202; gd_b = 116
        m1_r = 148; m1_g = 116; m1_b = 64
        m2_r = 104; m2_g = 78;  m2_b = 46
        m3_r = 62;  m3_g = 46;  m3_b = 30
        wt_r = 192; wt_g = 160; wt_b = 92
    } else if palette == 3 {
        // 漆黑鎏金
        wall_r = 22;  wall_g = 24;  wall_b = 26
        bg_r = 32 + mist / 2; bg_g = 36 + mist / 2; bg_b = 40 + mist / 2
        fr_r = 18;  fr_g = 18;  fr_b = 20
        gd_r = 226; gd_g = 188; gd_b = 98
        m1_r = 88;  m1_g = 78;  m1_b = 56
        m2_r = 142; m2_g = 116; m2_b = 68
        m3_r = 198; m3_g = 164; m3_b = 88
        wt_r = 44;  wt_g = 48;  wt_b = 52
    }

    var r: i64 = wall_r
    var g: i64 = wall_g
    var b: i64 = wall_b

    // Screen outer bounds: 4 panels of width 54px with 4px gap = 228px total centered at x=128
    let start_x: i64 = 14
    let panel_w: i64 = 54
    let gap: i64 = 4
    let rel_x = px - start_x

    if rel_x >= 0 && rel_x < 228 {
        let panel_idx = rel_x / (panel_w + gap)
        let local_x = rel_x % (panel_w + gap)

        // Slight perspective stagger per folding panel (zig-zag height offset)
        let top_y: i64 = if (panel_idx & 1) == 0 { 14 } else { 20 }
        let bot_y: i64 = if (panel_idx & 1) == 0 { 144 } else { 150 }

        if local_x >= panel_w {
            // Hinge gap between panels
            if py == top_y + 24 || py == top_y + 25 || py == bot_y - 24 || py == bot_y - 25 {
                r = gd_r; g = gd_g; b = gd_b
            }
        } else if py >= top_y && py <= bot_y {
            let is_frame = local_x < 4 || local_x >= panel_w - 4 || py < top_y + 5 || py > bot_y - 5
            let is_inner_gold = local_x == 4 || local_x == panel_w - 5 || py == top_y + 5 || py == bot_y - 5
            if is_frame {
                r = fr_r; g = fr_g; b = fr_b
                // Decorative brass corner brackets
                if (local_x < 8 || local_x >= panel_w - 8) && (py < top_y + 9 || py > bot_y - 9) {
                    if (local_x == 2 || local_x == panel_w - 3) || (py == top_y + 2 || py == bot_y - 2) {
                        r = gd_r; g = gd_g; b = gd_b
                    }
                }
            } else if is_inner_gold {
                r = gd_r; g = gd_g; b = gd_b
            } else {
                // Continuous landscape coordinate spanning across all 4 panels
                let sx = panel_idx * panel_w + local_x + md * 37
                r = bg_r; g = bg_g; b = bg_b

                // Red/Gold sun disc on panel 2 or 3 depending on mood
                let sun_x: i64 = 152 - md * 28
                let sun_y: i64 = 48 + md * 4
                let sdx = px - sun_x
                let sdy = py - sun_y
                if sdx * sdx + sdy * sdy <= 100 {
                    r = if palette == 3 { gd_r } else { 196 }
                    g = if palette == 3 { gd_g } else { 88 }
                    b = if palette == 3 { gd_b } else { 62 }
                }

                // Distant peak layer 1 (softest)
                let wave1 = abs_i(((sx * 3) % 120) - 60)
                let wave1b = abs_i(((sx * 2 + 40) % 90) - 45)
                let r1 = 56 + (wave1 * 5) / 10 + (wave1b * 4) / 10
                if py >= r1 {
                    r = m1_r; g = m1_g; b = m1_b
                }

                // Mid peak layer 2
                let wave2 = abs_i(((sx * 4 + 28) % 140) - 70)
                let r2 = 76 + (wave2 * 5) / 10
                if py >= r2 {
                    r = m2_r; g = m2_g; b = m2_b
                }

                // River water mist band
                if py >= 108 && py <= bot_y - 6 {
                    let ripple = ((px + py * 3 + md * 7) % 19) == 0
                    if ripple {
                        r = bg_r; g = bg_g; b = bg_b
                    } else {
                        r = wt_r; g = wt_g; b = wt_b
                    }
                }

                // Foreground rocky bank layer 3
                let wave3 = abs_i(((sx * 5 + 15) % 160) - 80)
                let r3 = 112 + (wave3 * 5) / 12
                if py >= r3 && (panel_idx == 0 || panel_idx == 3) {
                    r = m3_r; g = m3_g; b = m3_b
                }

                // Lone sailboat (孤舟) on the misty water in panel 1/2
                let boat_x: i64 = 108 + md * 12
                let boat_y: i64 = 122
                let bdx = px - boat_x
                let bdy = py - boat_y
                if bdy >= 0 && bdy <= 3 && abs_i(bdx) <= 7 - bdy {
                    r = fr_r; g = fr_g; b = fr_b
                }
                // Sail triangle
                if bdy >= -10 && bdy < 0 && bdx >= -1 && bdx <= (bdy + 10) / 2 {
                    r = if palette == 3 { gd_r } else { 246 }
                    g = if palette == 3 { gd_g } else { 240 }
                    b = if palette == 3 { gd_b } else { 226 }
                }
            }
        }
    }

    // Vermilion seal chop (lower-right of panel 3)
    if px >= 214 && px <= 226 && py >= 126 && py <= 138 {
        let border = px == 214 || px == 226 || py == 126 || py == 138
        if border || ((px ^ py) & 1) == 0 {
            r = 182; g = 66; b = 52
        }
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    (255 << 24) | (fb << 16) | (fg << 8) | fr
}
