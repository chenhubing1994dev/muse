// grace/xuanji_grace_cloud.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代祥云纹直绘引擎
// Pure fixed-point swirling Song-dynasty ruyi-cloud (祥云 / 如意云头) procedural renderer
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=天青流云, 1=朱砂瑞云, 2=鎏金紫云, 3=松烟淡云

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

// Fast triangle-wave sine approximation in Q8 (-256..256)
fn tri_sin(t: i64) -> i64 {
    let m = ((t % 1024) + 1024) % 1024
    if m < 256 { return m }
    if m < 768 { return 512 - m }
    m - 1024
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, drift: i64) -> i64 {
    let sx = px + (drift & 3) * 23
    let sy = py + (drift & 3) * 11

    // Undulating Song silk cloud ribbon baseline
    let wave1 = (tri_sin(sx * 4) * 18) / 256
    let wave2 = (tri_sin(sx * 7 + 256) * 9) / 256
    let y_rel = sy + wave1 + wave2

    // Swirling ruyi cloud-head lobes placed along staggered tile grid
    let tile_x = 84
    let tile_y = 54
    let row = y_rel / tile_y
    let shift = if (row & 1) == 1 { tile_x / 2 } else { 0 }
    let tx = (sx + shift) % tile_x
    let ty = y_rel % tile_y

    let dx = tx - 42
    let dy = ty - 27
    let d_main = isqrt(dx * dx + dy * dy)
    let d_left = isqrt((dx + 19) * (dx + 19) + (dy - 4) * (dy - 4))
    let d_right = isqrt((dx - 19) * (dx - 19) + (dy + 3) * (dy + 3))

    // Min SDF of triple-lobe ruyi cloud head
    var d = d_main
    if d_left < d { d = d_left }
    if d_right < d { d = d_right }

    // Concentric auspicious outline halo (祥云勾边)
    let in_core = d <= 15
    let in_inner_line = d > 15 && d <= 17
    let in_outer_band = d > 17 && d <= 23
    let in_outer_line = d > 23 && d <= 25
    let in_tail = abs_i(ty - 27) <= 3 && tx > 4 && tx < 80

    // Paper weave & subtle vertical gradient
    let weave = (((px * 37 + py * 71 + (px ^ py) * 11) & 7) - 3)
    let grad = (py * 24) / h

    // Default: 天青流云 (Song celadon sky + ivory silk cloud + antique gold trim)
    var bg_r: i64 = 104 - grad / 2; var bg_g: i64 = 142 - grad / 2; var bg_b: i64 = 136 - grad / 3
    var cl_r: i64 = 244; var cl_g: i64 = 240; var cl_b: i64 = 228
    var ln_r: i64 = 198; var ln_g: i64 = 166; var ln_b: i64 = 102
    var bd_r: i64 = 142; var bd_g: i64 = 178; var bd_b: i64 = 168

    if palette == 1 {
        // 朱砂瑞云
        bg_r = 162 - grad / 2; bg_g = 62 - grad / 3; bg_b = 50 - grad / 3
        cl_r = 248; cl_g = 238; cl_b = 216
        ln_r = 216; ln_g = 178; ln_b = 102
        bd_r = 198; bd_g = 94;  bd_b = 76
    } else if palette == 2 {
        // 鎏金紫云
        bg_r = 32;  bg_g = 30;  bg_b = 46
        cl_r = 218; cl_g = 186; cl_b = 114
        ln_r = 246; ln_g = 232; ln_b = 192
        bd_r = 74;  bd_g = 64;  bd_b = 92
    } else if palette == 3 {
        // 松烟淡云
        bg_r = 240 - grad / 3; bg_g = 236 - grad / 3; bg_b = 224 - grad / 3
        cl_r = 250; cl_g = 248; cl_b = 242
        ln_r = 68;  ln_g = 72;  ln_b = 70
        bd_r = 176; bd_g = 174; bd_b = 168
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    if in_core {
        r = cl_r; g = cl_g; b = cl_b
    } else if in_inner_line || in_outer_line {
        r = ln_r; g = ln_g; b = ln_b
    } else if in_outer_band || in_tail {
        r = bd_r; g = bd_g; b = bd_b
    }

    let fr = clamp255(r + weave)
    let fg = clamp255(g + weave)
    let fb = clamp255(b + weave)
    4278190080 + fb * 65536 + fg * 256 + fr
}
