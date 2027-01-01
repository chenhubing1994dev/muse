// grace/xuanji_grace_qimen_array.grace — 璇玑 · Grace 0.3.8 Wasm32 《奇门遁甲·九宫八门紫微星阵》引擎 (29th Grace Wasm32 · 100th Wasm32 Milestone · Module #136)
// Pure fixed-point 256x160 RGBA Qimen Dunjia Nine-Palace Eight-Gate Ziwei Array (洛书九宫 · 八门金环 · 紫微星核 · 太极灵阵)
// 4 arrays: 0=紫微九宫, 1=青绿奇门, 2=鎏金八门, 3=朱砂玄阵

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
    let grain = (((px * 43 + py * 71 + (px ^ py) * 17) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 紫微九宫 (Night Indigo & Imperial Gold)
    var bgr: i64 = 24;  var bgg: i64 = 28;  var bgb: i64 = 48
    var au_r: i64 = 236; var au_g: i64 = 198; var au_b: i64 = 104
    var jade_r: i64 = 96; var jade_g: i64 = 198; var jade_b: i64 = 176
    var core_r: i64 = 224; var core_g: i64 = 84; var core_b: i64 = 68

    if palette == 1 {
        // 青绿奇门 (Song Celadon Xuan Paper)
        bgr = 242; bgg = 238; bgb = 224
        au_r = 62;  au_g = 112; au_b = 98
        jade_r = 198; jade_g = 158; jade_b = 76
        core_r = 188; core_g = 62;  core_b = 48
    } else if palette == 2 {
        // 鎏金八门 (Obsidian & Bright Gold)
        bgr = 20;  bgg = 20;  bgb = 24
        au_r = 250; au_g = 216; au_b = 118
        jade_r = 212; jade_g = 132; jade_b = 64
        core_r = 246; core_g = 236; core_b = 196
    } else if palette == 3 {
        // 朱砂玄阵 (Cinnabar Scroll)
        bgr = 246; bgg = 236; bgb = 218
        au_r = 184; au_g = 56;  au_b = 46
        jade_r = 208; jade_g = 166; jade_b = 82
        core_r = 46;  core_g = 76;  core_b = 72
    }

    let cx = w / 2
    let cy = h / 2
    let dx = px - cx
    let dy = py - cy
    let adx = abs_i(dx)
    let ady = abs_i(dy)
    let r2 = dx * dx + dy * dy

    var r: i64 = bgr + grain
    var g: i64 = bgg + grain
    var b: i64 = bgb + grain

    // 1. Outer Celestial Eight-Gate Ring (r in 62..68) & Inner Ring (r in 44..48)
    if (r2 >= 3844 && r2 <= 4624) || (r2 >= 1936 && r2 <= 2304) {
        r = au_r; g = au_g; b = au_b
    }

    // 2. Eight-Gate Octagonal Spokes (0, 45, 90, 135 deg) between inner and outer ring
    if r2 >= 1936 && r2 <= 4624 {
        let on_axis = (adx <= 2) || (ady <= 2)
        let on_diag = abs_i(adx - ady) <= 2
        if on_axis || on_diag {
            r = jade_r; g = jade_g; b = jade_b
        }
    }

    // 3. Lo-Shu 3x3 Nine-Palace Grid (square [-42..42] x [-42..42])
    if adx <= 42 && ady <= 42 {
        let on_box = (adx >= 40 || ady >= 40)
        let on_grid = (abs_i(adx - 14) <= 1 || abs_i(ady - 14) <= 1)
        if on_box || on_grid {
            r = au_r; g = au_g; b = au_b
        } else {
            // Subtle sacred glow inside each palace modulated by mood
            let cell = ((dx + 42) / 28) * 3 + ((dy + 42) / 28)
            if ((cell + md) & 1) == 0 {
                r = (r * 4 + jade_r) / 5
                g = (g * 4 + jade_g) / 5
                b = (b * 4 + jade_b) / 5
            }
        }
    }

    // 4. Central Ziwei Star Core (中宫紫微星 · 100th Wasm32 Seal)
    if r2 <= 144 {
        r = core_r; g = core_g; b = core_b
        if adx <= 2 || ady <= 2 || r2 <= 25 {
            r = au_r; g = au_g; b = au_b
        }
    }

    // 5. Four-Corner Dipper Stars (北斗四曜)
    let c1 = (adx - 86) * (adx - 86) + (ady - 48) * (ady - 48)
    let c2 = (adx - 102) * (adx - 102) + (ady - 28) * (ady - 28)
    if c1 <= 16 || c2 <= 12 {
        r = au_r; g = au_g; b = au_b
    }

    // Classic Song brass frame
    if px == 5 || px == w - 6 || py == 5 || py == h - 6 {
        r = au_r; g = au_g; b = au_b
    }

    let rr = clamp255(r)
    let gg = clamp255(g)
    let bb = clamp255(b)
    (255 << 24) | (bb << 16) | (gg << 8) | rr
}
