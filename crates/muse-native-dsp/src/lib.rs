//! Zero-dependency native Rust DSP & frame-analysis kernels for Muse.
//!
//! Exports a minimal, stable C ABI (`cdylib`) loaded via `ctypes` by `muse.native_dsp`,
//! providing 25x-125x speedups over pure-Python sample loops with deterministic IEEE-754
//! round-ties-to-even parity (`0 LSB` difference vs Python `int(round(...))`).

use std::f64::consts::PI;

#[inline]
fn clamp_f64(v: f64, lo: f64, hi: f64) -> f64 {
    if v < lo {
        lo
    } else if v > hi {
        hi
    } else {
        v
    }
}

#[inline]
fn round_to_i16(v: f64) -> i16 {
    let clamped = clamp_f64(v, -1.0, 1.0);
    let scaled = (clamped * 32767.0).round_ties_even();
    clamp_f64(scaled, -32767.0, 32767.0) as i16
}

#[inline]
fn shape_core<T: Copy + Into<f64>>(
    samples: &[T],
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_rms_dbfs: f64,
    gain_db: f64,
    soft_knee: f64,
    ceiling: f64,
    fade_in_ms: i32,
    fade_out_ms: i32,
    out: &mut [i16],
) -> usize {
    let n = samples.len();
    if n == 0 || sample_rate <= 0 {
        return 0;
    }

    let mut first = 0usize;
    while first < n && samples[first].into().abs() < silence_threshold {
        first += 1;
    }
    let mut last = n - 1;
    while last > first && samples[last].into().abs() < silence_threshold {
        last -= 1;
    }

    let (start, end) = if first >= n {
        (0usize, n)
    } else {
        let lead_ms = if lead_pad_ms < 0 { 0 } else { lead_pad_ms } as f64;
        let tail_ms = if tail_pad_ms < 0 { 0 } else { tail_pad_ms } as f64;
        let lead = ((sample_rate as f64) * (lead_ms / 1000.0)).round_ties_even() as usize;
        let tail = ((sample_rate as f64) * (tail_ms / 1000.0)).round_ties_even() as usize;
        (first.saturating_sub(lead), (last + 1 + tail).min(n))
    };

    let m = end - start;
    if m == 0 || m > out.len() {
        return 0;
    }

    let slice = &samples[start..end];
    let mut active_sum = 0.0_f64;
    let mut active_cnt = 0usize;
    let mut all_sum = 0.0_f64;
    for &raw in slice {
        let v: f64 = raw.into();
        let sq = v * v;
        all_sum += sq;
        if v.abs() >= 0.008 {
            active_sum += sq;
            active_cnt += 1;
        }
    }

    let rms = if active_cnt > 0 {
        (active_sum / (active_cnt as f64)).sqrt()
    } else {
        (all_sum / (m as f64)).sqrt()
    };
    let target_rms = 10.0_f64.powf((target_rms_dbfs + gain_db) / 20.0);
    let raw_scale = if rms > 1e-4 { target_rms / rms } else { 1.0 };
    let scale = clamp_f64(raw_scale, 0.35, 3.2);

    let knee = clamp_f64(soft_knee, 0.5, 0.88);
    let ceil_val = clamp_f64(ceiling, knee + 0.02, 0.96);
    let headroom = ceil_val - knee;
    let inv_headroom = 1.0 / headroom;

    let fi_ms = if fade_in_ms < 0 { 0 } else { fade_in_ms } as f64;
    let fo_ms = if fade_out_ms < 0 { 0 } else { fade_out_ms } as f64;
    let fade_in_n = (m / 3).min(((sample_rate as f64) * (fi_ms / 1000.0)).round_ties_even() as usize);
    let fade_out_n = (m / 3).min(((sample_rate as f64) * (fo_ms / 1000.0)).round_ties_even() as usize);

    let fade_in_denom = fade_in_n as f64;
    let fade_out_denom = fade_out_n as f64;
    let fade_out_start = m.saturating_sub(fade_out_n);

    for (idx, &raw) in slice.iter().enumerate() {
        let mut v = raw.into() * scale;
        let av = v.abs();
        if av > knee {
            let shaped = knee + headroom * ((av - knee) * inv_headroom).tanh();
            v = if v >= 0.0 { shaped } else { -shaped };
        }
        if fade_in_n > 1 && idx < fade_in_n {
            v *= 0.5 * (1.0 - (PI * (idx as f64) / fade_in_denom).cos());
        }
        if fade_out_n > 1 && idx >= fade_out_start {
            let rem = (m - 1) - idx;
            v *= 0.5 * (1.0 - (PI * (rem as f64) / fade_out_denom).cos());
        }
        out[idx] = round_to_i16(v);
    }

    m
}

#[no_mangle]
pub unsafe extern "C" fn muse_shape_and_encode_pcm16_f32(
    samples_ptr: *const f32,
    n: usize,
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_rms_dbfs: f64,
    gain_db: f64,
    soft_knee: f64,
    ceiling: f64,
    fade_in_ms: i32,
    fade_out_ms: i32,
    out_ptr: *mut i16,
    out_cap: usize,
) -> usize {
    if samples_ptr.is_null() || out_ptr.is_null() || n == 0 || out_cap == 0 {
        return 0;
    }
    let samples = std::slice::from_raw_parts(samples_ptr, n);
    let out = std::slice::from_raw_parts_mut(out_ptr, out_cap);
    shape_core(
        samples,
        sample_rate,
        silence_threshold,
        lead_pad_ms,
        tail_pad_ms,
        target_rms_dbfs,
        gain_db,
        soft_knee,
        ceiling,
        fade_in_ms,
        fade_out_ms,
        out,
    )
}

#[no_mangle]
pub unsafe extern "C" fn muse_shape_and_encode_pcm16_f64(
    samples_ptr: *const f64,
    n: usize,
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_rms_dbfs: f64,
    gain_db: f64,
    soft_knee: f64,
    ceiling: f64,
    fade_in_ms: i32,
    fade_out_ms: i32,
    out_ptr: *mut i16,
    out_cap: usize,
) -> usize {
    if samples_ptr.is_null() || out_ptr.is_null() || n == 0 || out_cap == 0 {
        return 0;
    }
    let samples = std::slice::from_raw_parts(samples_ptr, n);
    let out = std::slice::from_raw_parts_mut(out_ptr, out_cap);
    shape_core(
        samples,
        sample_rate,
        silence_threshold,
        lead_pad_ms,
        tail_pad_ms,
        target_rms_dbfs,
        gain_db,
        soft_knee,
        ceiling,
        fade_in_ms,
        fade_out_ms,
        out,
    )
}

#[inline]
fn trim_norm_core<T: Copy + Into<f64>>(
    samples: &[T],
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_peak: f64,
    out: &mut [i16],
) -> usize {
    let n = samples.len();
    if n == 0 || sample_rate <= 0 {
        return 0;
    }
    let mut first = 0usize;
    while first < n && samples[first].into().abs() < silence_threshold {
        first += 1;
    }
    let mut last = n - 1;
    while last > first && samples[last].into().abs() < silence_threshold {
        last -= 1;
    }
    let (start, end) = if first >= n {
        (0usize, n)
    } else {
        let lead_ms = if lead_pad_ms < 0 { 0 } else { lead_pad_ms } as f64;
        let tail_ms = if tail_pad_ms < 0 { 0 } else { tail_pad_ms } as f64;
        let lead = ((sample_rate as f64) * (lead_ms / 1000.0)).round_ties_even() as usize;
        let tail = ((sample_rate as f64) * (tail_ms / 1000.0)).round_ties_even() as usize;
        (first.saturating_sub(lead), (last + 1 + tail).min(n))
    };
    let m = end - start;
    if m == 0 || m > out.len() {
        return 0;
    }
    let slice = &samples[start..end];
    let mut peak = 0.0_f64;
    for &raw in slice {
        let av = raw.into().abs();
        if av > peak {
            peak = av;
        }
    }
    let scale = if peak > 0.02 { target_peak / peak } else { 1.0 };
    for (idx, &raw) in slice.iter().enumerate() {
        out[idx] = round_to_i16(raw.into() * scale);
    }
    m
}

#[no_mangle]
pub unsafe extern "C" fn muse_trim_and_normalize_pcm16_f32(
    samples_ptr: *const f32,
    n: usize,
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_peak: f64,
    out_ptr: *mut i16,
    out_cap: usize,
) -> usize {
    if samples_ptr.is_null() || out_ptr.is_null() || n == 0 || out_cap == 0 {
        return 0;
    }
    let samples = std::slice::from_raw_parts(samples_ptr, n);
    let out = std::slice::from_raw_parts_mut(out_ptr, out_cap);
    trim_norm_core(
        samples,
        sample_rate,
        silence_threshold,
        lead_pad_ms,
        tail_pad_ms,
        target_peak,
        out,
    )
}

#[no_mangle]
pub unsafe extern "C" fn muse_trim_and_normalize_pcm16_f64(
    samples_ptr: *const f64,
    n: usize,
    sample_rate: i32,
    silence_threshold: f64,
    lead_pad_ms: i32,
    tail_pad_ms: i32,
    target_peak: f64,
    out_ptr: *mut i16,
    out_cap: usize,
) -> usize {
    if samples_ptr.is_null() || out_ptr.is_null() || n == 0 || out_cap == 0 {
        return 0;
    }
    let samples = std::slice::from_raw_parts(samples_ptr, n);
    let out = std::slice::from_raw_parts_mut(out_ptr, out_cap);
    trim_norm_core(
        samples,
        sample_rate,
        silence_threshold,
        lead_pad_ms,
        tail_pad_ms,
        target_peak,
        out,
    )
}

#[no_mangle]
pub unsafe extern "C" fn muse_encode_stereo_panned_pcm16(
    mono_ptr: *const i16,
    n_samples: usize,
    pan: f64,
    out_ptr: *mut i16,
    out_cap: usize,
) -> usize {
    if mono_ptr.is_null() || out_ptr.is_null() || n_samples == 0 || out_cap < n_samples * 2 {
        return 0;
    }
    let clamped_pan = clamp_f64(pan, -0.85, 0.85);
    let theta = (clamped_pan + 1.0) * (PI / 4.0);
    let sqrt2 = std::f64::consts::SQRT_2;
    let gain_l = theta.cos() * sqrt2;
    let gain_r = theta.sin() * sqrt2;

    let mono = std::slice::from_raw_parts(mono_ptr, n_samples);
    let out = std::slice::from_raw_parts_mut(out_ptr, n_samples * 2);
    for (idx, &s) in mono.iter().enumerate() {
        let sf = s as f64;
        let lv = clamp_f64((sf * gain_l).round_ties_even(), -32767.0, 32767.0) as i16;
        let rv = clamp_f64((sf * gain_r).round_ties_even(), -32767.0, 32767.0) as i16;
        out[idx * 2] = lv;
        out[idx * 2 + 1] = rv;
    }
    n_samples
}

#[no_mangle]
pub unsafe extern "C" fn muse_detect_adaptive_scene_cuts_f64(
    scores_ptr: *const f64,
    n: usize,
    adaptive_ratio: f64,
    min_content_val: f64,
    window_width: i32,
    min_gap_frames: i32,
    out_frames: *mut i32,
    out_scores: *mut f64,
    out_ratios: *mut f64,
    out_cap: usize,
) -> usize {
    if scores_ptr.is_null()
        || out_frames.is_null()
        || out_scores.is_null()
        || out_ratios.is_null()
        || n == 0
        || out_cap == 0
    {
        return 0;
    }
    let raw = std::slice::from_raw_parts(scores_ptr, n);
    let w = if window_width < 1 { 1usize } else { window_width as usize };
    let gap = if min_gap_frames < 1 { 1isize } else { min_gap_frames as isize };

    let frames_out = std::slice::from_raw_parts_mut(out_frames, out_cap);
    let scores_out = std::slice::from_raw_parts_mut(out_scores, out_cap);
    let ratios_out = std::slice::from_raw_parts_mut(out_ratios, out_cap);

    let mut prefix = Vec::with_capacity(n + 1);
    prefix.push(0.0_f64);
    let mut running = 0.0_f64;
    for &x in raw {
        if x > 0.0 {
            running += x;
        }
        prefix.push(running);
    }

    let mut count = 0usize;
    let mut last_cut: isize = -gap;

    for i in 0..n {
        let val = if raw[i] < 0.0 { 0.0 } else { raw[i] };
        if val < min_content_val || ((i as isize) - last_cut) < gap {
            continue;
        }
        let lo = i.saturating_sub(w);
        let hi = (i + w + 1).min(n);
        let cnt = (hi - lo).saturating_sub(1);
        let local_mean = if cnt > 0 {
            let s = (prefix[i] - prefix[lo]) + (prefix[hi] - prefix[i + 1]);
            (s.max(0.0)) / (cnt as f64)
        } else {
            0.0
        };
        let denom = if local_mean < 0.25 { 0.25 } else { local_mean };
        let ratio = val / denom;
        if ratio >= adaptive_ratio {
            if count < out_cap {
                frames_out[count] = i as i32;
                scores_out[count] = val;
                ratios_out[count] = ratio;
                count += 1;
            }
            last_cut = i as isize;
        }
    }
    count
}

#[inline]
fn biquad_slice_in_place(data: &mut [f64], b0: f64, b1: f64, b2: f64, a1: f64, a2: f64) {
    let mut x1 = 0.0_f64;
    let mut x2 = 0.0_f64;
    let mut y1 = 0.0_f64;
    let mut y2 = 0.0_f64;
    for slot in data.iter_mut() {
        let x = *slot;
        let y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
        *slot = y;
        x2 = x1;
        x1 = x;
        y2 = y1;
        y1 = y;
    }
}

#[no_mangle]
pub unsafe extern "C" fn muse_biquad_f64(
    in_ptr: *const f64,
    n: usize,
    b0: f64,
    b1: f64,
    b2: f64,
    a1: f64,
    a2: f64,
    out_ptr: *mut f64,
) -> usize {
    if in_ptr.is_null() || out_ptr.is_null() || n == 0 {
        return 0;
    }
    let src = std::slice::from_raw_parts(in_ptr, n);
    let dst = std::slice::from_raw_parts_mut(out_ptr, n);
    let mut x1 = 0.0_f64;
    let mut x2 = 0.0_f64;
    let mut y1 = 0.0_f64;
    let mut y2 = 0.0_f64;
    for i in 0..n {
        let x = src[i];
        let y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
        dst[i] = y;
        x2 = x1;
        x1 = x;
        y2 = y1;
        y1 = y;
    }
    n
}

/// Exact ITU-R BS.1770-4 / EBU R128 integrated loudness (De Man bilinear K-weighting).
/// Returns 0 on success (writes raw unrounded LUFS or -inf to `*out_lufs`), -1 on invalid input.
#[no_mangle]
pub unsafe extern "C" fn muse_ebu_r128_integrated_lufs_f64(
    ch_ptrs: *const *const f64,
    n_ch: usize,
    n_samples: usize,
    fs: i32,
    weights_ptr: *const f64,
    out_lufs: *mut f64,
) -> i32 {
    if ch_ptrs.is_null() || out_lufs.is_null() || n_ch == 0 || fs < 8000 {
        return -1;
    }
    let block = (0.4_f64 * (fs as f64)) as usize;
    let step = (0.1_f64 * (fs as f64)) as usize;
    if block == 0 || step == 0 || n_samples < block {
        return -1;
    }

    // BS.1770-4 K-weighting coefficients (exact match to cinematic_factory._k_weighting)
    let g = 3.999843853973347_f64;
    let q = 0.7071752369554196_f64;
    let fc = 1681.974450955533_f64;
    let k1 = (PI * fc / (fs as f64)).tan();
    let vh = 10.0_f64.powf(g / 20.0);
    let vb = vh.powf(0.4996667741545416);
    let a0_1 = 1.0 + k1 / q + k1 * k1;
    let s_b0 = (vh + vb * k1 / q + k1 * k1) / a0_1;
    let s_b1 = 2.0 * (k1 * k1 - vh) / a0_1;
    let s_b2 = (vh - vb * k1 / q + k1 * k1) / a0_1;
    let s_a1 = 2.0 * (k1 * k1 - 1.0) / a0_1;
    let s_a2 = (1.0 - k1 / q + k1 * k1) / a0_1;

    let q2 = 0.5003270373238773_f64;
    let fc2 = 38.13547087602444_f64;
    let k2 = (PI * fc2 / (fs as f64)).tan();
    let a0_2 = 1.0 + k2 / q2 + k2 * k2;
    let h_b0 = 1.0_f64;
    let h_b1 = -2.0_f64;
    let h_b2 = 1.0_f64;
    let h_a1 = 2.0 * (k2 * k2 - 1.0) / a0_2;
    let h_a2 = (1.0 - k2 / q2 + k2 * k2) / a0_2;

    let ptrs = std::slice::from_raw_parts(ch_ptrs, n_ch);
    let weights: Vec<f64> = if weights_ptr.is_null() {
        vec![1.0_f64; n_ch]
    } else {
        std::slice::from_raw_parts(weights_ptr, n_ch).to_vec()
    };

    let n_blocks = ((n_samples - block) / step) + 1;
    let mut block_powers = vec![0.0_f64; n_blocks * n_ch];
    let inv_block = 1.0 / (block as f64);

    // Filter one channel at a time to stay L2/L3 cache friendly and avoid holding all channels
    let mut work = vec![0.0_f64; n_samples];
    for c in 0..n_ch {
        let p = ptrs[c];
        if p.is_null() {
            return -1;
        }
        let src = std::slice::from_raw_parts(p, n_samples);
        work.copy_from_slice(src);
        biquad_slice_in_place(&mut work, s_b0, s_b1, s_b2, s_a1, s_a2);
        biquad_slice_in_place(&mut work, h_b0, h_b1, h_b2, h_a1, h_a2);

        if block == step * 4 {
            let n_sub = n_blocks + 3;
            let mut sub_sums = vec![0.0_f64; n_sub];
            for (s_idx, slot) in sub_sums.iter_mut().enumerate() {
                let start = s_idx * step;
                let mut s = 0.0_f64;
                for &v in &work[start..start + step] {
                    s += v * v;
                }
                *slot = s;
            }
            for b_idx in 0..n_blocks {
                let sum_sq = sub_sums[b_idx]
                    + sub_sums[b_idx + 1]
                    + sub_sums[b_idx + 2]
                    + sub_sums[b_idx + 3];
                block_powers[b_idx * n_ch + c] = sum_sq * inv_block;
            }
        } else {
            for b_idx in 0..n_blocks {
                let start = b_idx * step;
                let mut sum_sq = 0.0_f64;
                for &v in &work[start..start + block] {
                    sum_sq += v * v;
                }
                block_powers[b_idx * n_ch + c] = sum_sq * inv_block;
            }
        }
    }

    let calc_lufs = |z: &[f64]| -> f64 {
        let mut total = 0.0_f64;
        for c in 0..n_ch {
            total += weights[c] * z[c];
        }
        if total > 0.0 {
            -0.691 + 10.0 * total.log10()
        } else {
            f64::NEG_INFINITY
        }
    };

    let mut gated_indices = Vec::with_capacity(n_blocks);
    let mut mean_gated = vec![0.0_f64; n_ch];
    for b_idx in 0..n_blocks {
        let z = &block_powers[b_idx * n_ch..(b_idx + 1) * n_ch];
        if calc_lufs(z) > -70.0 {
            gated_indices.push(b_idx);
            for c in 0..n_ch {
                mean_gated[c] += z[c];
            }
        }
    }
    if gated_indices.is_empty() {
        *out_lufs = f64::NEG_INFINITY;
        return 0;
    }
    let inv_gated = 1.0 / (gated_indices.len() as f64);
    for c in 0..n_ch {
        mean_gated[c] *= inv_gated;
    }
    let relative = calc_lufs(&mean_gated) - 10.0;

    let mut mean_final = vec![0.0_f64; n_ch];
    let mut final_cnt = 0usize;
    for &b_idx in &gated_indices {
        let z = &block_powers[b_idx * n_ch..(b_idx + 1) * n_ch];
        if calc_lufs(z) > relative {
            final_cnt += 1;
            for c in 0..n_ch {
                mean_final[c] += z[c];
            }
        }
    }
    if final_cnt == 0 {
        *out_lufs = f64::NEG_INFINITY;
        return 0;
    }
    let inv_final = 1.0 / (final_cnt as f64);
    for c in 0..n_ch {
        mean_final[c] *= inv_final;
    }
    *out_lufs = calc_lufs(&mean_final);
    0
}

#[no_mangle]
pub unsafe extern "C" fn muse_compute_energy_mask_i16(
    pcm_ptr: *const i16,
    total_samples: usize,
    samples_per_win: usize,
    thresh_sq: f64,
    out_mask: *mut u8,
    out_cap: usize,
) -> usize {
    if pcm_ptr.is_null() || out_mask.is_null() || total_samples == 0 || samples_per_win == 0 || out_cap == 0 {
        return 0;
    }
    let pcm = std::slice::from_raw_parts(pcm_ptr, total_samples);
    let mask = std::slice::from_raw_parts_mut(out_mask, out_cap);
    let full_wins = total_samples / samples_per_win;
    let rem = total_samples % samples_per_win;
    let needed = full_wins + if rem > 0 { 1 } else { 0 };
    if needed > out_cap {
        return 0;
    }
    let inv_win = 1.0 / (samples_per_win as f64);
    for w in 0..full_wins {
        let base = w * samples_per_win;
        let mut s = 0.0_f64;
        for &v in &pcm[base..base + samples_per_win] {
            let vf = v as f64;
            s += vf * vf;
        }
        mask[w] = if (s * inv_win) >= thresh_sq { 1 } else { 0 };
    }
    if rem > 0 {
        let base = full_wins * samples_per_win;
        let mut s = 0.0_f64;
        for &v in &pcm[base..total_samples] {
            let vf = v as f64;
            s += vf * vf;
        }
        mask[full_wins] = if (s / (rem as f64)) >= thresh_sq { 1 } else { 0 };
    }
    needed
}

// ---------------------------------------------------------------------------
// Next-Gen Native Kernels: Visual Backdrop, SimHash64/POPCNT, SIMD Cosine,
// and Monte Carlo Unit-Economics Simulator
// ---------------------------------------------------------------------------

#[inline]
fn splitmix64(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9E37_79B9_7F4A_7C15);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

/// Zero-allocation UTF-8 + CJK 3-shingle SimHash64 fingerprint.
#[no_mangle]
pub unsafe extern "C" fn muse_simhash64_utf8(bytes_ptr: *const u8, len: usize) -> u64 {
    if bytes_ptr.is_null() || len == 0 {
        return 0;
    }
    let raw = std::slice::from_raw_parts(bytes_ptr, len);
    let text = match std::str::from_utf8(raw) {
        Ok(s) => s,
        Err(_) => return 0,
    };
    let mut weights = [0i32; 64];
    let mut ring = [0u32; 3];
    let mut count = 0usize;

    for ch in text.chars() {
        if ch.is_whitespace() || ch.is_ascii_punctuation() {
            continue;
        }
        let cp = ch.to_ascii_lowercase() as u32;
        ring[0] = ring[1];
        ring[1] = ring[2];
        ring[2] = cp;
        count += 1;

        let seed = if count >= 3 {
            ((ring[0] as u64) << 42) ^ ((ring[1] as u64) << 21) ^ (ring[2] as u64)
        } else {
            (cp as u64).wrapping_mul(0x517C_C1B7_2722_0A95)
        };
        let h = splitmix64(seed);
        for bit in 0..64 {
            if ((h >> bit) & 1) != 0 {
                weights[bit] += 1;
            } else {
                weights[bit] -= 1;
            }
        }
    }
    if count == 0 {
        return 0;
    }
    let mut sig = 0u64;
    for (bit, &w) in weights.iter().enumerate() {
        if w > 0 {
            sig |= 1u64 << bit;
        }
    }
    sig
}

/// Hardware POPCNT greedy near-duplicate clustering over 64-bit SimHashes.
/// Writes cluster id `0..cluster_count-1` to `out_cluster_ids` and returns `cluster_count`.
#[no_mangle]
pub unsafe extern "C" fn muse_hamming_cluster_u64(
    hashes_ptr: *const u64,
    n: usize,
    max_dist: u32,
    out_cluster_ids: *mut i32,
) -> usize {
    if hashes_ptr.is_null() || out_cluster_ids.is_null() || n == 0 {
        return 0;
    }
    let hashes = std::slice::from_raw_parts(hashes_ptr, n);
    let out = std::slice::from_raw_parts_mut(out_cluster_ids, n);
    let mut centroids: Vec<u64> = Vec::with_capacity(n.min(256));

    for (idx, &h) in hashes.iter().enumerate() {
        let mut assigned = -1i32;
        for (c_idx, &cent) in centroids.iter().enumerate() {
            if (h ^ cent).count_ones() <= max_dist {
                assigned = c_idx as i32;
                break;
            }
        }
        if assigned < 0 {
            assigned = centroids.len() as i32;
            centroids.push(h);
        }
        out[idx] = assigned;
    }
    centroids.len()
}

/// 8-lane unrolled SIMD-friendly f32 cosine similarity batch scorer.
#[no_mangle]
pub unsafe extern "C" fn muse_cosine_topk_f32(
    query_ptr: *const f32,
    matrix_ptr: *const f32,
    n_rows: usize,
    dim: usize,
    out_scores_ptr: *mut f32,
) -> usize {
    if query_ptr.is_null()
        || matrix_ptr.is_null()
        || out_scores_ptr.is_null()
        || n_rows == 0
        || dim == 0
    {
        return 0;
    }
    let q = std::slice::from_raw_parts(query_ptr, dim);
    let mat = std::slice::from_raw_parts(matrix_ptr, n_rows.saturating_mul(dim));
    let out = std::slice::from_raw_parts_mut(out_scores_ptr, n_rows);

    let mut q_norm_sq = 0.0_f32;
    for &qv in q {
        q_norm_sq += qv * qv;
    }
    if q_norm_sq <= 1e-12 {
        for slot in out.iter_mut() {
            *slot = 0.0;
        }
        return n_rows;
    }
    let inv_q_norm = 1.0_f32 / q_norm_sq.sqrt();
    let chunks8 = dim / 8;
    let base_tail = chunks8 * 8;

    for r in 0..n_rows {
        let row = &mat[r * dim..(r + 1) * dim];
        let mut dot0 = 0.0_f32;
        let mut dot1 = 0.0_f32;
        let mut nrm0 = 0.0_f32;
        let mut nrm1 = 0.0_f32;

        for c in 0..chunks8 {
            let k = c * 8;
            dot0 += q[k] * row[k]
                + q[k + 1] * row[k + 1]
                + q[k + 2] * row[k + 2]
                + q[k + 3] * row[k + 3];
            dot1 += q[k + 4] * row[k + 4]
                + q[k + 5] * row[k + 5]
                + q[k + 6] * row[k + 6]
                + q[k + 7] * row[k + 7];
            nrm0 += row[k] * row[k]
                + row[k + 1] * row[k + 1]
                + row[k + 2] * row[k + 2]
                + row[k + 3] * row[k + 3];
            nrm1 += row[k + 4] * row[k + 4]
                + row[k + 5] * row[k + 5]
                + row[k + 6] * row[k + 6]
                + row[k + 7] * row[k + 7];
        }
        let mut dot = dot0 + dot1;
        let mut nrm = nrm0 + nrm1;
        for k in base_tail..dim {
            dot += q[k] * row[k];
            nrm += row[k] * row[k];
        }
        out[r] = if nrm > 1e-12 {
            (dot * inv_q_norm) / nrm.sqrt()
        } else {
            0.0
        };
    }
    n_rows
}

/// Single-pass dual-spotlight cinema editorial RGB backdrop generator (`h * w * 3` bytes).
#[no_mangle]
pub unsafe extern "C" fn muse_render_editorial_backdrop_rgb(
    width: usize,
    height: usize,
    accent_r: u8,
    accent_g: u8,
    accent_b: u8,
    secondary_r: u8,
    secondary_g: u8,
    secondary_b: u8,
    grid_step: usize,
    out_rgb_ptr: *mut u8,
    out_cap: usize,
) -> usize {
    let needed = width.saturating_mul(height).saturating_mul(3);
    if out_rgb_ptr.is_null() || width == 0 || height == 0 || out_cap < needed {
        return 0;
    }
    let out = std::slice::from_raw_parts_mut(out_rgb_ptr, needed);
    let wf = width as f32;
    let hf = height as f32;
    let short = wf.min(hf);

    let cx1 = wf * 0.84;
    let cy1 = hf * 0.16;
    let inv_r1_sq = 1.0_f32 / ((short * 0.68).max(32.0)).powi(2);

    let cx2 = wf * 0.14;
    let cy2 = hf * 0.84;
    let inv_r2_sq = 1.0_f32 / ((short * 0.58).max(32.0)).powi(2);

    let ar = accent_r as f32;
    let ag = accent_g as f32;
    let ab = accent_b as f32;
    let sr = secondary_r as f32;
    let sg = secondary_g as f32;
    let sb = secondary_b as f32;
    let vig_h = ((height as f32) * 0.10).max(24.0);

    // Precompute X terms for both spotlights to avoid recomputing per row
    let mut dx1_sq = Vec::with_capacity(width);
    let mut dx2_sq = Vec::with_capacity(width);
    for x in 0..width {
        let xf = x as f32;
        dx1_sq.push((xf - cx1) * (xf - cx1) * inv_r1_sq);
        dx2_sq.push((xf - cx2) * (xf - cx2) * inv_r2_sq);
    }

    for y in 0..height {
        let yf = y as f32;
        let ratio = yf / (hf - 1.0).max(1.0);
        let warmth = (-((ratio - 0.26) * (ratio - 0.26)) / 0.14).exp();
        let base_r = 8.0 + ratio * 10.0 + ar * 0.065 * warmth;
        let base_g = 10.0 + ratio * 12.0 + ag * 0.065 * warmth;
        let base_b = 16.0 + ratio * 18.0 + ab * 0.075 * warmth;

        let dy1_sq = (yf - cy1) * (yf - cy1) * inv_r1_sq;
        let dy2_sq = (yf - cy2) * (yf - cy2) * inv_r2_sq;

        let vig_keep = if yf < vig_h {
            let t = 1.0 - (yf / vig_h);
            1.0 - 0.26 * t * t
        } else if yf > hf - 1.0 - vig_h {
            let t = 1.0 - ((hf - 1.0 - yf) / vig_h);
            1.0 - 0.28 * t * t
        } else {
            1.0
        };

        let is_grid_row = grid_step >= 16 && y > 0 && (y % grid_step == 0);
        let row_base = y * width * 3;

        for x in 0..width {
            let d1 = dx1_sq[x] + dy1_sq;
            let g1 = if d1 < 3.2 { (-d1 * 1.35).exp() * 0.24 } else { 0.0 };
            let d2 = dx2_sq[x] + dy2_sq;
            let g2 = if d2 < 3.2 { (-d2 * 1.45).exp() * 0.16 } else { 0.0 };

            let mut r = (base_r + ar * g1 + sr * g2) * vig_keep;
            let mut g = (base_g + ag * g1 + sg * g2) * vig_keep;
            let mut b = (base_b + ab * g1 + sb * g2) * vig_keep;

            if is_grid_row || (grid_step >= 16 && x > 0 && (x % grid_step == 0)) {
                r = r * 0.96 + 9.0;
                g = g * 0.96 + 10.0;
                b = b * 0.96 + 12.0;
            }

            let idx = row_base + x * 3;
            out[idx] = r.clamp(0.0, 255.0) as u8;
            out[idx + 1] = g.clamp(0.0, 255.0) as u8;
            out[idx + 2] = b.clamp(0.0, 255.0) as u8;
        }
    }
    needed
}

/// Deterministic Xoshiro256** Monte Carlo unit-economics & hourly-yield simulator.
/// Writes 8 summary metrics into `out_metrics_ptr`:
/// `[mean_net, std_net, p10_net, p50_net, p90_net, prob_profitable, prob_target_hit, mean_hourly_yield]`
#[no_mangle]
pub unsafe extern "C" fn muse_monte_carlo_profit_sweep(
    trials: usize,
    seed: u64,
    price: f64,
    unit_cost: f64,
    fixed_cost: f64,
    base_traffic: f64,
    conv_mean: f64,
    conv_std: f64,
    refund_rate: f64,
    cac_per_visitor: f64,
    hours_invested: f64,
    target_profit: f64,
    out_metrics_ptr: *mut f64,
) -> i32 {
    if out_metrics_ptr.is_null() || trials < 8 {
        return -1;
    }
    let n = trials.min(250_000);
    let mut s = [
        splitmix64(seed),
        splitmix64(seed.wrapping_add(1)),
        splitmix64(seed.wrapping_add(2)),
        splitmix64(seed.wrapping_add(3)),
    ];
    let mut next_u64 = || -> u64 {
        let result = s[1].wrapping_mul(5).rotate_left(7).wrapping_mul(9);
        let t = s[1] << 17;
        s[2] ^= s[0];
        s[3] ^= s[1];
        s[1] ^= s[2];
        s[0] ^= s[3];
        s[2] ^= t;
        s[3] = s[3].rotate_left(45);
        result
    };
    let mut next_f64 = || -> f64 {
        ((next_u64() >> 11) as f64) * (1.0 / ((1u64 << 53) as f64))
    };

    let mut profits = Vec::with_capacity(n);
    let mut sum = 0.0_f64;
    let mut sum_sq = 0.0_f64;
    let mut profitable_cnt = 0usize;
    let mut target_cnt = 0usize;
    let safe_hours = hours_invested.max(0.25);
    let net_margin_per_sale = price * (1.0 - refund_rate.clamp(0.0, 0.95)) - unit_cost;

    for _ in 0..n {
        let u1 = next_f64().clamp(1e-12, 1.0 - 1e-12);
        let u2 = next_f64();
        let z0 = (-2.0 * u1.ln()).sqrt() * (2.0 * PI * u2).cos();
        let z1 = (-2.0 * u1.ln()).sqrt() * (2.0 * PI * u2).sin();

        let traffic_mult = (1.0 + 0.22 * z0).clamp(0.25, 2.8);
        let visitors = (base_traffic * traffic_mult).max(0.0);
        let conv = (conv_mean + conv_std * z1).clamp(0.0005, 0.65);
        let buyers = (visitors * conv).round();
        let ad_spend = visitors * cac_per_visitor.max(0.0);
        let net = buyers * net_margin_per_sale - fixed_cost - ad_spend;

        profits.push(net);
        sum += net;
        sum_sq += net * net;
        if net > 0.0 {
            profitable_cnt += 1;
        }
        if net >= target_profit {
            target_cnt += 1;
        }
    }

    profits.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let nf = n as f64;
    let mean = sum / nf;
    let var = ((sum_sq / nf) - mean * mean).max(0.0);
    let std_dev = var.sqrt();
    let p10 = profits[(n * 10) / 100];
    let p50 = profits[n / 2];
    let p90 = profits[(n * 90) / 100];

    let out = std::slice::from_raw_parts_mut(out_metrics_ptr, 8);
    out[0] = mean;
    out[1] = std_dev;
    out[2] = p10;
    out[3] = p50;
    out[4] = p90;
    out[5] = (profitable_cnt as f64) / nf;
    out[6] = (target_cnt as f64) / nf;
    out[7] = mean / safe_hours;
    0
}


/// Compute per-window RMS dBFS and peak dBFS over interleaved/mono PCM16 samples
/// in a single linear pass, along with a p10 noise-floor estimate written to
/// `out_noise_floor_dbfs` (when non-null).
/// Returns the number of windows written, or 0 on invalid arguments.
#[no_mangle]
pub unsafe extern "C" fn muse_audio_envelope_i16(
    pcm_ptr: *const i16,
    total_samples: usize,
    samples_per_win: usize,
    out_rms_dbfs: *mut f32,
    out_peak_dbfs: *mut f32,
    out_cap: usize,
    out_noise_floor_dbfs: *mut f64,
) -> usize {
    if pcm_ptr.is_null()
        || out_rms_dbfs.is_null()
        || out_peak_dbfs.is_null()
        || total_samples == 0
        || samples_per_win == 0
        || out_cap == 0
    {
        return 0;
    }
    let pcm = std::slice::from_raw_parts(pcm_ptr, total_samples);
    let rms_out = std::slice::from_raw_parts_mut(out_rms_dbfs, out_cap);
    let peak_out = std::slice::from_raw_parts_mut(out_peak_dbfs, out_cap);
    let full_wins = total_samples / samples_per_win;
    let rem = total_samples % samples_per_win;
    let needed = full_wins + if rem > 0 { 1 } else { 0 };
    if needed > out_cap {
        return 0;
    }
    const INV_FULL_SCALE: f64 = 1.0 / 32768.0;
    const FLOOR_DB: f64 = -120.0;
    let to_dbfs = |amp: f64| -> f64 {
        if amp <= 1e-6 {
            FLOOR_DB
        } else {
            (20.0 * amp.log10()).max(FLOOR_DB)
        }
    };

    let mut rms_sorted: Vec<f64> = if !out_noise_floor_dbfs.is_null() {
        Vec::with_capacity(needed)
    } else {
        Vec::new()
    };

    let process_window = |slice: &[i16]| -> (f64, f64) {
        let mut sum_sq = 0.0_f64;
        let mut max_abs = 0_i32;
        for &s in slice {
            let v = s as i32;
            let av = v.abs();
            if av > max_abs {
                max_abs = av;
            }
            let vf = (s as f64) * INV_FULL_SCALE;
            sum_sq += vf * vf;
        }
        let rms = (sum_sq / (slice.len() as f64)).sqrt();
        let peak = (max_abs as f64) * INV_FULL_SCALE;
        (to_dbfs(rms), to_dbfs(peak))
    };

    for w in 0..full_wins {
        let base = w * samples_per_win;
        let (r_db, p_db) = process_window(&pcm[base..base + samples_per_win]);
        rms_out[w] = r_db as f32;
        peak_out[w] = p_db as f32;
        if !out_noise_floor_dbfs.is_null() {
            rms_sorted.push(r_db);
        }
    }
    if rem > 0 {
        let base = full_wins * samples_per_win;
        let (r_db, p_db) = process_window(&pcm[base..total_samples]);
        rms_out[full_wins] = r_db as f32;
        peak_out[full_wins] = p_db as f32;
        if !out_noise_floor_dbfs.is_null() {
            rms_sorted.push(r_db);
        }
    }
    if !out_noise_floor_dbfs.is_null() {
        rms_sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let p10_idx = (rms_sorted.len() * 10) / 100;
        *out_noise_floor_dbfs = rms_sorted[p10_idx];
    }
    needed
}


/// Compute grayscale (Y-plane u8) luminance & contrast QA statistics in a single pass.
/// Writes 6 f64 values into `out_stats_ptr`:
/// [0] mean_luma, [1] stddev_contrast, [2] black_fraction (<= black_thresh),
/// [3] highlight_fraction (>= white_thresh), [4] min_luma, [5] max_luma.
/// Returns 0 on success, -1 on invalid arguments.
#[no_mangle]
pub unsafe extern "C" fn muse_luma_stats_u8(
    luma_ptr: *const u8,
    n: usize,
    black_thresh: u8,
    white_thresh: u8,
    out_stats_ptr: *mut f64,
) -> i32 {
    if luma_ptr.is_null() || out_stats_ptr.is_null() || n == 0 {
        return -1;
    }
    let data = std::slice::from_raw_parts(luma_ptr, n);
    let mut hist = [0u64; 256];
    for &px in data {
        hist[px as usize] += 1;
    }
    let nf = n as f64;
    let mut sum = 0.0_f64;
    let mut sum_sq = 0.0_f64;
    let mut black_cnt = 0_u64;
    let mut white_cnt = 0_u64;
    let mut min_v = 255_u8;
    let mut max_v = 0_u8;
    for (val, &cnt) in hist.iter().enumerate() {
        if cnt == 0 {
            continue;
        }
        let v = val as u8;
        if v < min_v {
            min_v = v;
        }
        if v > max_v {
            max_v = v;
        }
        if v <= black_thresh {
            black_cnt += cnt;
        }
        if v >= white_thresh {
            white_cnt += cnt;
        }
        let vf = val as f64;
        let cf = cnt as f64;
        sum += vf * cf;
        sum_sq += vf * vf * cf;
    }
    let mean = sum / nf;
    let var = ((sum_sq / nf) - mean * mean).max(0.0);
    let out = std::slice::from_raw_parts_mut(out_stats_ptr, 6);
    out[0] = mean;
    out[1] = var.sqrt();
    out[2] = (black_cnt as f64) / nf;
    out[3] = (white_cnt as f64) / nf;
    out[4] = min_v as f64;
    out[5] = max_v as f64;
    0
}


/// Find top-K non-overlapping peak-energy sliding windows over per-window RMS dBFS values.
/// Writes selected window start indices into `out_starts` and mean-energy scores (0..100)
/// into `out_scores`. Returns the number of peaks written.
#[no_mangle]
pub unsafe extern "C" fn muse_energy_peak_windows(
    rms_dbfs_ptr: *const f32,
    n: usize,
    win_len: usize,
    min_gap: usize,
    top_k: usize,
    out_starts: *mut usize,
    out_scores: *mut f32,
) -> usize {
    if rms_dbfs_ptr.is_null()
        || out_starts.is_null()
        || out_scores.is_null()
        || n == 0
        || win_len == 0
        || win_len > n
        || top_k == 0
    {
        return 0;
    }
    let rms = std::slice::from_raw_parts(rms_dbfs_ptr, n);
    let num_pos = n - win_len + 1;
    let mut prefix = Vec::with_capacity(n + 1);
    prefix.push(0.0_f64);
    for &v in rms {
        let clamped = (v as f64).clamp(-90.0, 0.0);
        // Normalize [-90, 0] dBFS -> [0, 1] linear energy score
        let norm = (clamped + 90.0) / 90.0;
        prefix.push(prefix[prefix.len() - 1] + norm);
    }

    let inv_w = 1.0 / (win_len as f64);
    let mut candidates: Vec<(usize, f64)> = Vec::with_capacity(num_pos);
    for s in 0..num_pos {
        let mean_norm = (prefix[s + win_len] - prefix[s]) * inv_w;
        candidates.push((s, mean_norm * 100.0));
    }
    candidates.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));

    let starts_out = std::slice::from_raw_parts_mut(out_starts, top_k);
    let scores_out = std::slice::from_raw_parts_mut(out_scores, top_k);
    let gap = min_gap.max(win_len);
    let mut chosen: Vec<usize> = Vec::with_capacity(top_k);
    let mut count = 0_usize;

    for (start, score) in candidates {
        if count >= top_k {
            break;
        }
        let overlaps = chosen.iter().any(|&c| {
            if c > start { c - start < gap } else { start - c < gap }
        });
        if overlaps {
            continue;
        }
        chosen.push(start);
        starts_out[count] = start;
        scores_out[count] = score as f32;
        count += 1;
    }
    count
}
