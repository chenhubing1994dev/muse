// grace/xuanji_grace_fractal.grace — 璇玑 · Grace 0.3.8 Wasm32 青绿分形画境引擎
// Pure fixed-point (Q12) Julia / Mandelbrot Song-craft fractal evaluator
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 palettes: 0=青绿山岚, 1=朱砂丹霞, 2=宣纸焦墨, 3=金箔星云

fn clamp255(v: i64) -> i64 {
    if v < 0 { return 0 }
    if v > 255 { return 255 }
    v
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, seed: i64) -> i64 {
    // Map pixel to fixed-point Q12 complex plane (scale = 4096)
    let zx0 = ((px - w / 2) * 11500) / w
    let zy0 = ((py - h / 2) * 8600) / h

    // Choose classic aesthetic Julia constant based on seed (4 iconic Song-spiral basins)
    let mode = seed & 3
    var cx: i64 = -3072
    var cy: i64 = 614
    if mode == 1 {
        cx = -1638
        cy = 2457
    } else if mode == 2 {
        cx = 1167
        cy = 32
    } else if mode == 3 {
        cx = -3276
        cy = 638
    }

    var zx = zx0
    var zy = zy0
    var iter: i64 = 0
    let max_iter: i64 = 48

    while iter < max_iter {
        let zx2 = (zx * zx) / 4096
        let zy2 = (zy * zy) / 4096
        if zx2 + zy2 > 16384 {
            break
        }
        let nzy = (2 * zx * zy) / 4096 + cy
        zx = zx2 - zy2 + cx
        zy = nzy
        iter = iter + 1
    }

    var r: i64 = 24
    var g: i64 = 32
    var b: i64 = 29

    if iter == max_iter {
        if palette == 2 {
            // 宣纸焦墨: deep pine ink core
            r = 28; g = 30; b = 27
        } else if palette == 3 {
            // 金箔星云: obsidian lacquer core
            r = 18; g = 20; b = 26
        } else {
            r = 22; g = 36; b = 32
        }
    } else {
        let t = (iter * 255) / max_iter
        if palette == 0 {
            // 青绿山岚: Xuan paper -> Song celadon jade -> antique brass
            r = 240 - (t * 175) / 255
            g = 236 - (t * 118) / 255
            b = 222 - (t * 115) / 255
            if iter > 24 {
                r = r + ((iter - 24) * 4)
                g = g + ((iter - 24) * 3)
            }
        } else if palette == 1 {
            // 朱砂丹霞: warm ivory -> cinnabar vermilion -> deep ink
            r = 244 - (t * 86) / 255
            g = 228 - (t * 168) / 255
            b = 206 - (t * 164) / 255
        } else if palette == 2 {
            // 宣纸焦墨: crisp Song ink wash gradient
            let ink = 244 - (t * 210) / 255
            r = ink
            g = ink - 3
            b = ink - 10
        } else {
            // 金箔星云: obsidian indigo -> burnished 24K gold highlight
            r = 22 + (t * 204) / 255
            g = 28 + (t * 164) / 255
            b = 38 + (t * 76) / 255
        }
    }

    let cr = clamp255(r)
    let cg = clamp255(g)
    let cb = clamp255(b)
    // Pack as little-endian Uint32 RGBA (0xFF000000 | b<<16 | g<<8 | r)
    4278190080 + cb * 65536 + cg * 256 + cr
}
