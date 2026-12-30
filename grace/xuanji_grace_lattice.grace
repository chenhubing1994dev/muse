// grace/xuanji_grace_lattice.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代冰裂纹窗棂直绘引擎
// Pure fixed-point Voronoi / cellular distance-difference ice-crackle window lattice
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft styles: 0=楠木宣窗, 1=官窑冰裂, 2=漆金朱栏, 3=松烟月影

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

fn cell_hash(cx: i64, cy: i64, seed: i64) -> i64 {
    var h = cx * 374761393 + cy * 668265263 + seed * 1442695041
    h = (h ^ (h >> 13)) * 1274126177
    h ^ (h >> 16)
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, style: i64, seed: i64) -> i64 {
    // Check outer wooden window frame (border = 10 px)
    let in_frame = px < 10 || py < 10 || px >= w - 10 || py >= h - 10
    let in_inner_trim = !in_frame && (px < 14 || py < 14 || px >= w - 14 || py >= h - 14)

    // Voronoi cell grid (cell size = 40 px)
    let cs: i64 = 40
    let gx = px / cs
    let gy = py / cs

    var d1: i64 = 999999
    var d2: i64 = 999999
    var best_id: i64 = 0

    var dy: i64 = -1
    while dy <= 1 {
        var dx: i64 = -1
        while dx <= 1 {
            let nx = gx + dx
            let ny = gy + dy
            let h1 = cell_hash(nx, ny, seed)
            let h2 = cell_hash(ny + 7, nx - 3, seed + 19)
            let ox = ((h1 & 255) * 28) / 256 + 6
            let oy = ((h2 & 255) * 28) / 256 + 6
            let fx = nx * cs + ox
            let fy = ny * cs + oy
            let vx = px - fx
            let vy = py - fy
            let dist = vx * vx + vy * vy
            if dist < d1 {
                d2 = d1
                d1 = dist
                best_id = h1 & 31
            } else if dist < d2 {
                d2 = dist
            }
            dx = dx + 1
        }
        dy = dy + 1
    }

    // Distance gap between nearest and second-nearest Voronoi sites yields crisp crackle mullions
    let gap = d2 - d1
    let is_mullion = gap < 220
    let is_bevel = (!is_mullion) && (gap < 360)
    let grain = (((px * 41 + py * 89 + (px ^ py) * 17) & 15) - 7) / 2

    // Palette setup: bg (translucent paper/glaze), mullion (wood/gold crack), bevel
    var bg_r: i64 = 244; var bg_g: i64 = 238; var bg_b: i64 = 224
    var ml_r: i64 = 78;  var ml_g: i64 = 52;  var ml_b: i64 = 34
    var bv_r: i64 = 166; var bv_g: i64 = 136; var bv_b: i64 = 96

    if style == 1 {
        // 官窑冰裂: Song Ge-ware celadon glaze with iron-thread & gold-thread crackle
        bg_r = 186; bg_g = 208; bg_b = 198
        ml_r = 52;  ml_g = 56;  ml_b = 54
        bv_r = 186; bv_g = 152; bv_b = 92
    } else if style == 2 {
        // 漆金朱栏: warm ivory Xuan paper with cinnabar mullions & gold trim
        bg_r = 246; bg_g = 240; bg_b = 226
        ml_r = 156; ml_g = 52;  ml_b = 42
        bv_r = 204; bv_g = 168; bv_b = 96
    } else if style == 3 {
        // 松烟月影: nocturnal indigo paper glowing with moonlit crackle silver-gold
        bg_r = 28;  bg_g = 36;  bg_b = 44
        ml_r = 198; ml_g = 176; ml_b = 124
        bv_r = 68;  bv_g = 94;  bv_b = 92
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    if in_frame {
        r = ml_r - 12; g = ml_g - 10; b = ml_b - 8
    } else if in_inner_trim {
        r = bv_r; g = bv_g; b = bv_b
    } else if is_mullion {
        r = ml_r; g = ml_g; b = ml_b
    } else if is_bevel {
        r = bv_r; g = bv_g; b = bv_b
    } else {
        // Subtle per-pane tonal variance (glazed light passing through each crackled pane)
        let tint = (best_id - 16) / 2
        let sheen = ((w - px) * 14) / w - 6
        r = bg_r + tint + sheen
        g = bg_g + tint + sheen
        b = bg_b + tint + sheen
    }

    let fr = clamp255(r + grain)
    let fg = clamp255(g + grain)
    let fb = clamp255(b + grain)
    4278190080 + fb * 65536 + fg * 256 + fr
}
