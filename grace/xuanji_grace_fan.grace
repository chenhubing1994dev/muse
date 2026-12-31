// grace/xuanji_grace_fan.grace — 璇玑 · Grace 0.3.8 Wasm32 清风折扇引擎
// Pure fixed-point Song/Ming folding fan with bamboo ribs, brass pivot rivet, misty hill & ink blossoms
// 4 Song-craft palettes: 0=洒金宣扇, 1=青绿折扇, 2=乌金檀扇, 3=朱砂锦扇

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
    let grain = (((px * 29 + py * 61 + (px ^ py) * 17) & 15) - 7) / 2
    let md = mood & 3
    let mist = (py * 18) / h

    // Default palette 0: 洒金宣扇
    var bg_r: i64 = 238 - mist / 2; var bg_g: i64 = 234 - mist / 2; var bg_b: i64 = 224 - mist / 2
    var leaf_r: i64 = 248; var leaf_g: i64 = 242; var leaf_b: i64 = 224
    var rib_r: i64 = 152;  var rib_g: i64 = 112;  var rib_b: i64 = 66
    var rim_r: i64 = 212;  var rim_g: i64 = 176;  var rim_b: i64 = 94
    var ink_r: i64 = 58;   var ink_g: i64 = 78;   var ink_b: i64 = 70
    var acc_r: i64 = 186;  var acc_g: i64 = 72;   var acc_b: i64 = 56

    if palette == 1 {
        // 青绿折扇
        bg_r = 228; bg_g = 232; bg_b = 222
        leaf_r = 216; leaf_g = 230; leaf_b = 218
        rib_r = 88;   rib_g = 114;  rib_b = 96
        rim_r = 204;  rim_g = 174;  rim_b = 92
        ink_r = 46;   ink_g = 94;   ink_b = 80
        acc_r = 208;  acc_g = 166;  acc_b = 76
    } else if palette == 2 {
        // 乌金檀扇
        bg_r = 26;  bg_g = 24;  bg_b = 26
        leaf_r = 42;  leaf_g = 38;  leaf_b = 36
        rib_r = 128;  rib_g = 92;   rib_b = 54
        rim_r = 228;  rim_g = 192;  rim_b = 104
        ink_r = 198;  ink_g = 164;  ink_b = 88
        acc_r = 236;  acc_g = 206;  acc_b = 124
    } else if palette == 3 {
        // 朱砂锦扇
        bg_r = 244 - mist / 2; bg_g = 232 - mist / 2; bg_b = 220 - mist / 2
        leaf_r = 166; leaf_g = 62;  leaf_b = 50
        rib_r = 78;   rib_g = 42;   rib_b = 34
        rim_r = 232;  rim_g = 196;  rim_b = 106
        ink_r = 244;  ink_g = 226;  ink_b = 192
        acc_r = 238;  acc_g = 204;  acc_b = 112
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Pivot at bottom center (128, 142)
    let dx = px - (w / 2)
    let dy = 142 - py
    let r2 = dx * dx + dy * dy

    // Folding fan angular span: |dx| * 10 <= dy * 13 (approx +-52 deg)
    let in_sector = dy >= 0 && (abs_i(dx) * 10 <= dy * 13)
    let outer_edge = dy >= 0 && (abs_i(dx) * 10 <= dy * 13) && (abs_i(dx) * 10 >= dy * 13 - 26)

    // Subtle radial bamboo ribs via slope ratio
    let num_ribs = 12
    let rib_phase = if dy > 4 { ((dx * 60) / dy + 120) % 13 } else { 0 }
    let on_rib = in_sector && r2 <= 12544 && (rib_phase == 0 || rib_phase == 1)

    if in_sector && r2 >= 18 && r2 <= 14884 {
        // Paper leaf zone (r in [46, 120] -> r2 in [2116, 14400])
        if r2 >= 2116 && r2 <= 14400 {
            r = leaf_r; g = leaf_g; b = leaf_b

            // Subtle gold-fleck sprinkle (洒金)
            let fleck = (px * 73 + py * 137 + md * 41) & 127
            if fleck == 3 || fleck == 7 {
                r = rim_r; g = rim_g; b = rim_b
            }

            // Soft ink mountain ridge painted across fan arc
            let mx = px + md * 23
            let ridge = 72 + abs_i(((mx * 3) % 90) - 45) / 2
            if py >= ridge && py <= 104 && r2 >= 2400 && r2 <= 12800 {
                r = ink_r; g = ink_g; b = ink_b
            }

            // Subtle falling blossom / ink dots
            let bdx = px - (98 + md * 18)
            let bdy = py - (52 + md * 5)
            if bdx * bdx + bdy * bdy <= 25 {
                r = acc_r; g = acc_g; b = acc_b
            }
            let bdx2 = px - (154 - md * 12)
            let bdy2 = py - (62 + md * 4)
            if bdx2 * bdx2 + bdy2 * bdy2 <= 16 {
                r = acc_r; g = acc_g; b = acc_b
            }

            // Faint rib shadow underneath translucent paper
            if on_rib {
                r = (r * 3 + rib_r) / 4
                g = (g * 3 + rib_g) / 4
                b = (b * 3 + rib_b) / 4
            }

            // Gold inner trim lines along top & bottom arcs of fan leaf
            if (r2 >= 13456 && r2 <= 14400) || (r2 >= 2116 && r2 <= 2401) {
                r = rim_r; g = rim_g; b = rim_b
            }
        } else if r2 < 2116 {
            // Exposed lower bamboo ribs
            if on_rib || outer_edge {
                r = rib_r; g = rib_g; b = rib_b
            }
        }

        // Heavy outer guard sticks (大骨)
        if outer_edge && r2 <= 14641 {
            r = rib_r; g = rib_g; b = rib_b
        }
    }

    // Outer rim edge
    if in_sector && r2 > 14400 && r2 <= 14884 {
        r = rib_r; g = rib_g; b = rib_b
    }

    // Brass pivot rivet (扇钉) at (128, 142)
    if r2 <= 36 {
        r = rim_r; g = rim_g; b = rim_b
    }
    if r2 <= 9 {
        r = rib_r; g = rib_g; b = rib_b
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
