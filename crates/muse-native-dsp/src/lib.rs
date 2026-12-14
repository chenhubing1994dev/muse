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
            let mut s = 0.0_f64;
            for j in lo..i {
                let v = raw[j];
                if v > 0.0 {
                    s += v;
                }
            }
            for j in (i + 1)..hi {
                let v = raw[j];
                if v > 0.0 {
                    s += v;
                }
            }
            s / (cnt as f64)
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

        for b_idx in 0..n_blocks {
            let start = b_idx * step;
            let mut sum_sq = 0.0_f64;
            for &v in &work[start..start + block] {
                sum_sq += v * v;
            }
            block_powers[b_idx * n_ch + c] = sum_sq * inv_block;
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
