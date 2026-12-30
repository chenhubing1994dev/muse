// grace/xuanji_grace_lotus.grace — 璇玑 · Grace 0.3.8 Wasm32 宋代出水清莲图引擎
// Pure fixed-point layered lotus petals, jade lily pad with notch & veins, concentric water ripples
// Returns packed 0xFFBBGGRR (32-bit RGBA) per pixel for zero-copy Uint32Array ImageData rendering
// 4 Song-craft palettes: 0=宣纸青莲, 1=墨韵白莲, 2=金箔御莲, 3=朱砂红莲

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

// Returns 0=bg, 1=petal_main, 2=stamen, 3=petal_tip, 4=pad, 5=pad_vein, 6=ripple, 7=stem
fn eval_lotus_flower(px: i64, py: i64, cx: i64, cy: i64, rad: i64, phase: i64) -> i64 {
    let dx = px - cx
    let dy = py - cy
    let d2 = dx * dx + dy * dy
    let max_r = rad + 6
    if d2 > max_r * max_r { return 0 }
    let d = isqrt(d2)
    // Golden stamen core
    if d * 10 <= rad * 22 / 10 {
        if ((dx * 3 + dy * 5 + phase) & 3) == 0 || d <= rad / 6 {
            return 2
        }
        return 3
    }
    // Pseudo-angle octant modulation for layered lotus petals (8 outer + 8 inner)
    let ax = abs_i(dx)
    let ay = abs_i(dy)
    let m1 = abs_i(ax - ay)
    let m2 = abs_i(ax * 2 - ay)
    let m3 = abs_i(ay * 2 - ax)
    let lobe_a = if m1 < 8 { 1 } else if m2 < 6 || m3 < 6 { 2 } else { 0 }

    // Outer petal band (upward bowl feel: slightly fuller above and sideways)
    let dy_bias = if dy > 0 { dy * 13 / 10 } else { dy }
    let bd = isqrt(dx * dx + dy_bias * dy_bias)
    if bd <= rad - 2 && lobe_a == 1 {
        if bd * 10 >= rad * 7 { return 3 }
        return 1
    }
    if bd <= rad - 6 + (phase & 3) && lobe_a == 2 {
        if bd * 10 >= rad * 65 / 10 { return 3 }
        return 1
    }
    // Broad petal silhouette fill
    if bd <= rad * 78 / 100 && (ax * 3 + ay * 2) > rad * 4 / 10 {
        let wave = ((ax - ay) + (phase * 5)) & 15
        if wave < 5 || wave > 11 {
            return 1
        }
    }
    0
}

pub fn eval_pixel_rgba(px: i64, py: i64, w: i64, h: i64, palette: i64, ripple: i64) -> i64 {
    let grain = (((px * 37 + py * 73 + (px ^ py) * 17) & 15) - 7) / 2
    let mist = (py * 20) / h
    let ph = ripple & 3

    // Default palette 0: 宣纸青莲
    var bg_r: i64 = 242 - mist; var bg_g: i64 = 240 - mist; var bg_b: i64 = 230 - mist
    var pt_r: i64 = 196; var pt_g: i64 = 212; var pt_b: i64 = 204
    var ed_r: i64 = 108; var ed_g: i64 = 148; var ed_b: i64 = 136
    var ct_r: i64 = 212; var ct_g: i64 = 172; var ct_b: i64 = 84
    var pd_r: i64 = 64;  var pd_g: i64 = 102; var pd_b: i64 = 89
    var vn_r: i64 = 122; var vn_g: i64 = 156; var vn_b: i64 = 138
    var rp_r: i64 = 186; var rp_g: i64 = 198; var rp_b: i64 = 192

    if palette == 1 {
        // 墨韵白莲
        bg_r = 236 - mist; bg_g = 236 - mist; bg_b = 232 - mist
        pt_r = 248; pt_g = 246; pt_b = 240
        ed_r = 160; ed_g = 164; ed_b = 158
        ct_r = 206; ct_g = 168; ct_b = 76
        pd_r = 46;  pd_g = 58;  pd_b = 52
        vn_r = 108; vn_g = 122; vn_b = 114
        rp_r = 198; rp_g = 202; rp_b = 198
    } else if palette == 2 {
        // 金箔御莲
        bg_r = 24;  bg_g = 24;  bg_b = 28
        pt_r = 228; pt_g = 190; pt_b = 98
        ed_r = 154; ed_g = 116; ed_b = 46
        ct_r = 188; ct_g = 68;  ct_b = 54
        pd_r = 52;  pd_g = 76;  pd_b = 64
        vn_r = 168; vn_g = 138; vn_b = 72
        rp_r = 76;  rp_g = 72;  rp_b = 58
    } else if palette == 3 {
        // 朱砂红莲
        bg_r = 246 - mist; bg_g = 238 - mist; bg_b = 226 - mist
        pt_r = 212; pt_g = 102; pt_b = 88
        ed_r = 156; ed_g = 52;  ed_b = 42
        ct_r = 230; ct_g = 190; ct_b = 88
        pd_r = 58;  pd_g = 90;  pd_b = 74
        vn_r = 116; vn_g = 148; vn_b = 124
        rp_r = 202; rp_g = 190; rp_b = 178
    }

    var r: i64 = bg_r
    var g: i64 = bg_g
    var b: i64 = bg_b

    // Concentric elliptical water ripples in lower half
    let rdx = px - 134
    let rdy = (py - 114) * 26 / 10
    let rd = isqrt(rdx * rdx + rdy * rdy)
    let rphase = (rd + ph * 6) % 24
    if py >= 90 && rd > 42 && rd < 118 && rphase < 2 {
        r = rp_r; g = rp_g; b = rp_b
    }

    // Jade lily pad (elliptical with V-notch and radial veins)
    let pdx = px - 138
    let pdy = (py - 110) * 24 / 10
    let pd_dist = isqrt(pdx * pdx + pdy * pdy)
    let in_notch = pdx > 0 && abs_i(pdy) * 10 < pdx * 5
    if pd_dist <= 58 && !in_notch {
        r = pd_r; g = pd_g; b = pd_b
        // Radial veins
        if pd_dist > 6 && (abs_i(pdx) < 2 || abs_i(pdy) < 2 || abs_i(abs_i(pdx) - abs_i(pdy)) < 2) {
            r = vn_r; g = vn_g; b = vn_b
        }
    }

    // Graceful ink stem rising to the lotus bloom
    let stem_x = 122 + ((h - py) * 6) / h
    if py >= 66 && py <= 110 && abs_i(px - stem_x) <= 2 {
        r = pd_r - 12; g = pd_g - 12; b = pd_b - 12
    }

    // Main lotus bloom
    let fl = eval_lotus_flower(px, py, 128, 64, 30 + ph * 2, ph)
    if fl == 1 {
        r = pt_r; g = pt_g; b = pt_b
    } else if fl == 2 {
        r = ct_r; g = ct_g; b = ct_b
    } else if fl == 3 {
        r = ed_r; g = ed_g; b = ed_b
    }

    // Small bud on the right
    let bud = eval_lotus_flower(px, py, 174, 86, 12, ph + 1)
    if bud == 1 {
        r = pt_r; g = pt_g; b = pt_b
    } else if bud == 2 {
        r = ct_r; g = ct_g; b = ct_b
    } else if bud == 3 {
        r = ed_r; g = ed_g; b = ed_b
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
