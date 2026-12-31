// grace/xuanji_grace_teapot.grace — 璇玑 · Grace 0.3.8 Wasm32 宜兴西施紫砂壶引擎
// Pure fixed-point 256x160 RGBA Yixing Zisha teapot with curved spout, ear handle, bead finial & rising tea steam
// 4 Zisha clay styles: 0=朱泥西施, 1=段泥秋月, 2=紫泥古韵, 3=黑星玄泥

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
    let grain = (((px * 31 + py * 59 + (px ^ py) * 17) & 15) - 7) / 2
    let md = mood & 3

    // Default palette 0: 朱泥西施 (Cinnabar red clay on warm Song parchment)
    var bg_r: i64 = 246;  var bg_g: i64 = 241;  var bg_b: i64 = 230
    var cl_r: i64 = 166;  var cl_g: i64 = 68;   var cl_b: i64 = 48
    var tr_r: i64 = 96;   var tr_g: i64 = 68;   var tr_b: i64 = 46
    var st_r: i64 = 224;  var st_g: i64 = 220;  var st_b: i64 = 212

    if palette == 1 {
        // 段泥秋月 (Golden buff duanni clay)
        bg_r = 242; bg_g = 238; bg_b = 226
        cl_r = 198; cl_g = 166; cl_b = 114
        tr_r = 88;  tr_g = 64;  tr_b = 44
    } else if palette == 2 {
        // 紫泥古韵 (Classic purple-brown zini clay)
        bg_r = 238; bg_g = 240; bg_b = 234
        cl_r = 108; cl_g = 68;  cl_b = 62
        tr_r = 72;  tr_g = 56;  tr_b = 44
    } else if palette == 3 {
        // 黑星玄泥 (Dark iron-black zisha on misty celadon)
        bg_r = 228; bg_g = 236; bg_b = 230
        cl_r = 56;  cl_g = 54;  cl_b = 58
        tr_r = 112; tr_g = 84;  tr_b = 56
    }

    let cx = w / 2
    let cy = h / 2 + 12
    let dx = px - cx
    let dy = py - cy

    // Background gradient
    var r: i64 = bg_r - (py / 16)
    var g: i64 = bg_g - (py / 18)
    var b: i64 = bg_b - (py / 20)

    // Rising tea steam wisps above spout & lid (modulated by mood)
    if py >= 16 && py <= cy - 22 {
        let wave1 = ((py + md * 11) % 24) - 12
        let sx1 = cx - 44 + (wave1 * wave1) / 28 - 4
        let sx2 = cx + 2 + ((py * 2 + md * 7) % 18) - 9
        if abs_i(px - sx1) <= 2 || abs_i(px - sx2) <= 1 {
            r = (r + st_r) / 2
            g = (g + st_g) / 2
            b = (b + st_b) / 2
        }
    }

    // Wooden tea tray platform (bottom)
    if py >= cy + 32 && py <= cy + 48 && abs_i(dx) <= 92 {
        let t_shade = 12 - (py - (cy + 32))
        r = tr_r + t_shade; g = tr_g + t_shade; b = tr_b + t_shade
        if py == cy + 32 || py == cy + 48 || abs_i(dx) >= 90 {
            r = r - 22; g = g - 20; b = b - 16
        }
    }

    // Contact shadow on tea tray
    if py >= cy + 30 && py <= cy + 36 && abs_i(dx) <= 44 {
        r = r - 32; g = g - 30; b = b - 26
    }

    // Ear handle on right side (elliptical ring centered at cx+42, cy-4)
    let hdx = px - (cx + 40)
    let hdy = py - (cy - 4)
    let hr2 = hdx * hdx + (hdy * hdy * 12) / 10
    if hr2 >= 225 && hr2 <= 484 && px >= cx + 28 {
        let hsh = 16 - (hdx + hdy) / 3
        r = cl_r + hsh; g = cl_g + hsh; b = cl_b + hsh
    }

    // Curved spout on left side (x in [cx-62, cx-32])
    if px >= cx - 64 && px <= cx - 30 {
        let sp_y = (cy + 6) - ((cx - 30) - px) * 7 / 10
        let dist_sp = abs_i(py - sp_y)
        let half_t = 5 + (px - (cx - 64)) / 9
        if dist_sp <= half_t {
            let ssh = 18 - dist_sp * 4
            r = cl_r + ssh; g = cl_g + ssh; b = cl_b + ssh
        }
    }

    // Teapot main pear/Xishi body (squashed sphere centered at cx, cy)
    let bx = (dx * 10) / 12
    let by = (dy * 10) / 9
    let br2 = bx * bx + by * by
    if br2 <= 1296 && dy >= -34 && dy <= 34 {
        let lx = dx + 14
        let ly = dy + 14
        let lit = 28 - (lx * lx + ly * ly) / 56
        r = cl_r + lit; g = cl_g + lit; b = cl_b + lit
        // Soft ceramic highlight
        if (dx + 16) * (dx + 16) + (dy + 12) * (dy + 12) <= 72 {
            r = r + 26; g = g + 24; b = b + 20
        }
        // Lid seam groove near top (dy in [-23, -21])
        if dy >= -23 && dy <= -21 && abs_i(dx) <= 26 {
            r = r - 38; g = g - 34; b = b - 30
        }
    }

    // Lid bead finial (round knob at cx, cy-35)
    let kx = px - cx
    let ky = py - (cy - 36)
    let kr2 = kx * kx + ky * ky
    if kr2 <= 49 {
        let klit = 22 - ((kx + 3) * (kx + 3) + (ky + 3) * (ky + 3)) / 3
        r = cl_r + klit; g = cl_g + klit; b = cl_b + klit
    }

    // Subtle fine sand-clay speckles (紫砂砂粒质感)
    if br2 <= 1296 && ((px * 53 + py * 97) & 31) == 0 {
        r = r + 14; g = g + 12; b = b + 8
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
