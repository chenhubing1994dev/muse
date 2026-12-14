/*
 * muse_core_compute_shim.c — C-ABI export bridge for `muse_compute_core.fascon.c`
 * (DSP kernels + True-SoA Telemetry Arena + `seq` Pipeline Scheduler + `bump_arena` DAG).
 */

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FASCON2_CRYPTO 1
#define fascon2_main muse_compute_fascon2_main
#define fascon2_arena_regions muse_compute_arena_regions
#define fascon2_arena_region_count muse_compute_arena_region_count
#define fascon2_mmio_regions muse_compute_mmio_regions
#define fascon2_mmio_region_count muse_compute_mmio_region_count
#include "muse_compute_core.fascon.c"
#undef fascon2_main
#undef fascon2_arena_regions
#undef fascon2_arena_region_count
#undef fascon2_mmio_regions
#undef fascon2_mmio_region_count

#if defined(_WIN32)
#define MUSE_API __declspec(dllexport)
#else
#define MUSE_API __attribute__((visibility("default")))
#endif

static inline size_t round_ties_even_to_size(double v) {
    double r = fsc_round_ties_even_f64(v);
    return r > 0.0 ? (size_t)r : 0u;
}

MUSE_API uint32_t muse_fascon_core_abi_version(void) {
    return 10007u; /* Fascon 1.0.0 unified core v7 (Phase 6 Deepening: Zero-Copy PIL RGBX, AVX2 RGB Sig, Native IVF K-Means, 28 Pillars) */
}

/* ───── Pillar 1: 7-Kernel Native DSP Suite ───── */

MUSE_API size_t muse_fascon_biquad_f64(
    const double *in_ptr,
    size_t n,
    double b0,
    double b1,
    double b2,
    double a1,
    double a2,
    double *out_ptr
) {
    if (!in_ptr || !out_ptr || n == 0) {
        return 0;
    }
    fsc_BiquadState st = {0.0, 0.0, 0.0, 0.0};
    size_t pos = 0;
    while (pos + 4096u <= n) {
        fsc_biquad_block_4096(in_ptr + pos, out_ptr + pos, &st, b0, b1, b2, a1, a2);
        pos += 4096u;
    }
    if (pos < n) {
        fsc_biquad_block_tail(in_ptr + pos, out_ptr + pos, n - pos, &st, b0, b1, b2, a1, a2);
    }
    return n;
}

static double sum_sq_f64_span(const double *ptr, size_t n) {
    double total = 0.0;
    size_t pos = 0;
    while (pos + 4096u <= n) {
        total += fsc_sum_sq_f64_4096(ptr + pos);
        pos += 4096u;
    }
    if (pos < n) {
        total += fsc_sum_sq_f64_tail(ptr + pos, n - pos);
    }
    return total;
}

static double calc_lufs_vec(const double *z, const double *weights, size_t n_ch) {
    double total = 0.0;
    for (size_t c = 0; c < n_ch; c++) {
        total += weights[c] * z[c];
    }
    return (total > 0.0) ? (-0.691 + 10.0 * log10(total)) : -INFINITY;
}

MUSE_API int muse_fascon_ebu_r128_integrated_lufs_f64(
    const double *const *ch_ptrs,
    size_t n_ch,
    size_t n_samples,
    int fs,
    const double *weights_ptr,
    double *out_lufs
) {
    if (!ch_ptrs || !out_lufs || n_ch == 0 || fs < 8000) {
        return -1;
    }
    size_t block = (size_t)(0.4 * (double)fs);
    size_t step = (size_t)(0.1 * (double)fs);
    if (block == 0 || step == 0 || n_samples < block) {
        return -1;
    }

    const double pi = 3.14159265358979323846;
    double g = 3.999843853973347;
    double q = 0.7071752369554196;
    double fc = 1681.974450955533;
    double k1 = tan(pi * fc / (double)fs);
    double vh = pow(10.0, g / 20.0);
    double vb = pow(vh, 0.4996667741545416);
    double a0_1 = 1.0 + k1 / q + k1 * k1;
    double s_b0 = (vh + vb * k1 / q + k1 * k1) / a0_1;
    double s_b1 = 2.0 * (k1 * k1 - vh) / a0_1;
    double s_b2 = (vh - vb * k1 / q + k1 * k1) / a0_1;
    double s_a1 = 2.0 * (k1 * k1 - 1.0) / a0_1;
    double s_a2 = (1.0 - k1 / q + k1 * k1) / a0_1;

    double q2 = 0.5003270373238773;
    double fc2 = 38.13547087602444;
    double k2 = tan(pi * fc2 / (double)fs);
    double a0_2 = 1.0 + k2 / q2 + k2 * k2;
    double h_b0 = 1.0;
    double h_b1 = -2.0;
    double h_b2 = 1.0;
    double h_a1 = 2.0 * (k2 * k2 - 1.0) / a0_2;
    double h_a2 = (1.0 - k2 / q2 + k2 * k2) / a0_2;

    size_t n_blocks = ((n_samples - block) / step) + 1u;
    double *weights = (double *)malloc(n_ch * sizeof(double));
    double *block_powers = (double *)calloc(n_blocks * n_ch, sizeof(double));
    double *work1 = (double *)malloc(n_samples * sizeof(double));
    double *work2 = (double *)malloc(n_samples * sizeof(double));
    size_t *gated_indices = (size_t *)malloc(n_blocks * sizeof(size_t));
    double *mean_gated = (double *)calloc(n_ch, sizeof(double));
    double *mean_final = (double *)calloc(n_ch, sizeof(double));
    if (!weights || !block_powers || !work1 || !work2 || !gated_indices || !mean_gated || !mean_final) {
        free(weights); free(block_powers); free(work1); free(work2);
        free(gated_indices); free(mean_gated); free(mean_final);
        return -1;
    }

    for (size_t c = 0; c < n_ch; c++) {
        weights[c] = weights_ptr ? weights_ptr[c] : 1.0;
    }

    double inv_block = 1.0 / (double)block;
    for (size_t c = 0; c < n_ch; c++) {
        const double *src = ch_ptrs[c];
        if (!src) {
            free(weights); free(block_powers); free(work1); free(work2);
            free(gated_indices); free(mean_gated); free(mean_final);
            return -1;
        }
        muse_fascon_biquad_f64(src, n_samples, s_b0, s_b1, s_b2, s_a1, s_a2, work1);
        muse_fascon_biquad_f64(work1, n_samples, h_b0, h_b1, h_b2, h_a1, h_a2, work2);
        for (size_t b = 0; b < n_blocks; b++) {
            double s = sum_sq_f64_span(work2 + b * step, block);
            block_powers[b * n_ch + c] = s * inv_block;
        }
    }

    size_t gated_cnt = 0;
    for (size_t b = 0; b < n_blocks; b++) {
        const double *z = block_powers + b * n_ch;
        if (calc_lufs_vec(z, weights, n_ch) > -70.0) {
            gated_indices[gated_cnt++] = b;
            for (size_t c = 0; c < n_ch; c++) {
                mean_gated[c] += z[c];
            }
        }
    }
    if (gated_cnt == 0) {
        *out_lufs = -INFINITY;
        goto cleanup;
    }
    double inv_gated = 1.0 / (double)gated_cnt;
    for (size_t c = 0; c < n_ch; c++) {
        mean_gated[c] *= inv_gated;
    }
    double relative = calc_lufs_vec(mean_gated, weights, n_ch) - 10.0;

    size_t final_cnt = 0;
    for (size_t i = 0; i < gated_cnt; i++) {
        const double *z = block_powers + gated_indices[i] * n_ch;
        if (calc_lufs_vec(z, weights, n_ch) > relative) {
            final_cnt++;
            for (size_t c = 0; c < n_ch; c++) {
                mean_final[c] += z[c];
            }
        }
    }
    if (final_cnt == 0) {
        *out_lufs = -INFINITY;
        goto cleanup;
    }
    double inv_final = 1.0 / (double)final_cnt;
    for (size_t c = 0; c < n_ch; c++) {
        mean_final[c] *= inv_final;
    }
    *out_lufs = calc_lufs_vec(mean_final, weights, n_ch);

cleanup:
    free(weights); free(block_powers); free(work1); free(work2);
    free(gated_indices); free(mean_gated); free(mean_final);
    return 0;
}

MUSE_API size_t muse_fascon_encode_stereo_panned_pcm16(
    const int16_t *mono_ptr,
    size_t n_samples,
    double pan,
    int16_t *out_ptr,
    size_t out_cap
) {
    if (!mono_ptr || !out_ptr || n_samples == 0 || out_cap < n_samples * 2u) {
        return 0;
    }
    const double pi = 3.14159265358979323846;
    const double sqrt2 = 1.41421356237309504880;
    double clamped = fsc_clamp_f64(pan, -0.85, 0.85);
    double theta = (clamped + 1.0) * (pi / 4.0);
    double gain_l = cos(theta) * sqrt2;
    double gain_r = sin(theta) * sqrt2;

    size_t pos = 0;
    while (pos + 4096u <= n_samples) {
        fsc_stereo_pan_block_4096(mono_ptr + pos, (int16_t (*)[2])(out_ptr + pos * 2u), gain_l, gain_r);
        pos += 4096u;
    }
    if (pos < n_samples) {
        fsc_stereo_pan_block_tail(mono_ptr + pos, (int16_t (*)[2])(out_ptr + pos * 2u), n_samples - pos, gain_l, gain_r);
    }
    return n_samples;
}

static double energy_sum_i16_span(const int16_t *ptr, size_t n) {
    double total = 0.0;
    size_t pos = 0;
    while (pos + 4096u <= n) {
        total += fsc_energy_sum_i16_4096(ptr + pos);
        pos += 4096u;
    }
    if (pos < n) {
        total += fsc_energy_sum_i16_tail(ptr + pos, n - pos);
    }
    return total;
}

MUSE_API size_t muse_fascon_compute_energy_mask_i16(
    const int16_t *pcm_ptr,
    size_t total_samples,
    size_t samples_per_win,
    double thresh_sq,
    uint8_t *out_mask,
    size_t out_cap
) {
    if (!pcm_ptr || !out_mask || total_samples == 0 || samples_per_win == 0 || out_cap == 0) {
        return 0;
    }
    size_t full_wins = total_samples / samples_per_win;
    size_t rem = total_samples % samples_per_win;
    size_t needed = full_wins + (rem > 0 ? 1u : 0u);
    if (needed > out_cap) {
        return 0;
    }
    double inv_win = 1.0 / (double)samples_per_win;
    for (size_t w = 0; w < full_wins; w++) {
        double s = energy_sum_i16_span(pcm_ptr + w * samples_per_win, samples_per_win);
        out_mask[w] = ((s * inv_win) >= thresh_sq) ? 1u : 0u;
    }
    if (rem > 0) {
        double s = energy_sum_i16_span(pcm_ptr + full_wins * samples_per_win, rem);
        out_mask[full_wins] = ((s / (double)rem) >= thresh_sq) ? 1u : 0u;
    }
    return needed;
}

MUSE_API size_t muse_fascon_trim_and_normalize_pcm16_f32(
    const float *samples_ptr,
    size_t n,
    int sample_rate,
    double silence_threshold,
    int lead_pad_ms,
    int tail_pad_ms,
    double target_peak,
    int16_t *out_ptr,
    size_t out_cap
) {
    if (!samples_ptr || !out_ptr || n == 0 || sample_rate <= 0 || out_cap == 0) {
        return 0;
    }
    size_t first = 0;
    while (first < n && fabs((double)samples_ptr[first]) < silence_threshold) {
        first++;
    }
    size_t last = n - 1u;
    while (last > first && fabs((double)samples_ptr[last]) < silence_threshold) {
        last--;
    }
    size_t start = 0, end = n;
    if (first < n) {
        size_t lead = round_ties_even_to_size((double)sample_rate * ((double)(lead_pad_ms < 0 ? 0 : lead_pad_ms) / 1000.0));
        size_t tail = round_ties_even_to_size((double)sample_rate * ((double)(tail_pad_ms < 0 ? 0 : tail_pad_ms) / 1000.0));
        start = (first > lead) ? (first - lead) : 0u;
        end = (last + 1u + tail < n) ? (last + 1u + tail) : n;
    }
    size_t m = end - start;
    if (m == 0 || m > out_cap) {
        return 0;
    }
    const float *slice = samples_ptr + start;
    double peak = 0.0;
    size_t pos = 0;
    while (pos + 4096u <= m) {
        peak = fsc_peak_abs_f32_4096(slice + pos, peak);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        float tail_buf[4096];
        memcpy(tail_buf, slice + pos, rem * sizeof(float));
        peak = fsc_peak_abs_f32_tail(tail_buf, rem, peak);
    }
    double scale = (peak > 0.02) ? (target_peak / peak) : 1.0;
    pos = 0;
    while (pos + 4096u <= m) {
        fsc_scale_encode_pcm16_f32_4096(slice + pos, out_ptr + pos, scale);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        float in_tail[4096];
        int16_t out_tail[4096];
        memcpy(in_tail, slice + pos, rem * sizeof(float));
        fsc_scale_encode_pcm16_f32_tail(in_tail, out_tail, rem, scale);
        memcpy(out_ptr + pos, out_tail, rem * sizeof(int16_t));
    }
    return m;
}

MUSE_API size_t muse_fascon_trim_and_normalize_pcm16_f64(
    const double *samples_ptr,
    size_t n,
    int sample_rate,
    double silence_threshold,
    int lead_pad_ms,
    int tail_pad_ms,
    double target_peak,
    int16_t *out_ptr,
    size_t out_cap
) {
    if (!samples_ptr || !out_ptr || n == 0 || sample_rate <= 0 || out_cap == 0) {
        return 0;
    }
    size_t first = 0;
    while (first < n && fabs(samples_ptr[first]) < silence_threshold) {
        first++;
    }
    size_t last = n - 1u;
    while (last > first && fabs(samples_ptr[last]) < silence_threshold) {
        last--;
    }
    size_t start = 0, end = n;
    if (first < n) {
        size_t lead = round_ties_even_to_size((double)sample_rate * ((double)(lead_pad_ms < 0 ? 0 : lead_pad_ms) / 1000.0));
        size_t tail = round_ties_even_to_size((double)sample_rate * ((double)(tail_pad_ms < 0 ? 0 : tail_pad_ms) / 1000.0));
        start = (first > lead) ? (first - lead) : 0u;
        end = (last + 1u + tail < n) ? (last + 1u + tail) : n;
    }
    size_t m = end - start;
    if (m == 0 || m > out_cap) {
        return 0;
    }
    const double *slice = samples_ptr + start;
    double peak = 0.0;
    size_t pos = 0;
    while (pos + 4096u <= m) {
        peak = fsc_peak_abs_f64_4096(slice + pos, peak);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        double tail_buf[4096];
        memcpy(tail_buf, slice + pos, rem * sizeof(double));
        peak = fsc_peak_abs_f64_tail(tail_buf, rem, peak);
    }
    double scale = (peak > 0.02) ? (target_peak / peak) : 1.0;
    pos = 0;
    while (pos + 4096u <= m) {
        fsc_scale_encode_pcm16_f64_4096(slice + pos, out_ptr + pos, scale);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        double in_tail[4096];
        int16_t out_tail[4096];
        memcpy(in_tail, slice + pos, rem * sizeof(double));
        fsc_scale_encode_pcm16_f64_tail(in_tail, out_tail, rem, scale);
        memcpy(out_ptr + pos, out_tail, rem * sizeof(int16_t));
    }
    return m;
}

MUSE_API size_t muse_fascon_shape_and_encode_pcm16_f32(
    const float *samples_ptr,
    size_t n,
    int sample_rate,
    double silence_threshold,
    int lead_pad_ms,
    int tail_pad_ms,
    double target_rms_dbfs,
    double gain_db,
    double soft_knee,
    double ceiling,
    int fade_in_ms,
    int fade_out_ms,
    int16_t *out_ptr,
    size_t out_cap
) {
    if (!samples_ptr || !out_ptr || n == 0 || sample_rate <= 0 || out_cap == 0) {
        return 0;
    }
    size_t first = 0;
    while (first < n && fabs((double)samples_ptr[first]) < silence_threshold) {
        first++;
    }
    size_t last = n - 1u;
    while (last > first && fabs((double)samples_ptr[last]) < silence_threshold) {
        last--;
    }
    size_t start = 0, end = n;
    if (first < n) {
        size_t lead = round_ties_even_to_size((double)sample_rate * ((double)(lead_pad_ms < 0 ? 0 : lead_pad_ms) / 1000.0));
        size_t tail = round_ties_even_to_size((double)sample_rate * ((double)(tail_pad_ms < 0 ? 0 : tail_pad_ms) / 1000.0));
        start = (first > lead) ? (first - lead) : 0u;
        end = (last + 1u + tail < n) ? (last + 1u + tail) : n;
    }
    size_t m = end - start;
    if (m == 0 || m > out_cap) {
        return 0;
    }
    const float *slice = samples_ptr + start;
    fsc_RmsAccumState rms_st = {0.0, 0.0, 0u};
    size_t pos = 0;
    while (pos + 4096u <= m) {
        fsc_rms_accum_f32_4096(slice + pos, &rms_st);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        float tail_buf[4096];
        memcpy(tail_buf, slice + pos, rem * sizeof(float));
        fsc_rms_accum_f32_tail(tail_buf, rem, &rms_st);
    }
    double rms = (rms_st.active_cnt > 0u)
        ? sqrt(rms_st.active_sum / (double)rms_st.active_cnt)
        : sqrt(rms_st.all_sum / (double)m);
    double target_rms = pow(10.0, (target_rms_dbfs + gain_db) / 20.0);
    double raw_scale = (rms > 1e-4) ? (target_rms / rms) : 1.0;
    double scale = fsc_clamp_f64(raw_scale, 0.35, 3.2);
    double knee = fsc_clamp_f64(soft_knee, 0.5, 0.88);
    double ceil_val = fsc_clamp_f64(ceiling, knee + 0.02, 0.96);
    double headroom = ceil_val - knee;
    double inv_headroom = 1.0 / headroom;
    size_t fi_cand = round_ties_even_to_size((double)sample_rate * ((double)(fade_in_ms < 0 ? 0 : fade_in_ms) / 1000.0));
    size_t fo_cand = round_ties_even_to_size((double)sample_rate * ((double)(fade_out_ms < 0 ? 0 : fade_out_ms) / 1000.0));
    size_t fade_in_n = (m / 3u < fi_cand) ? (m / 3u) : fi_cand;
    size_t fade_out_n = (m / 3u < fo_cand) ? (m / 3u) : fo_cand;
    size_t fade_out_start = (m > fade_out_n) ? (m - fade_out_n) : 0u;

    pos = 0;
    while (pos + 4096u <= m) {
        fsc_shape_encode_pcm16_f32_4096(
            slice + pos, out_ptr + pos, pos, m,
            scale, knee, headroom, inv_headroom,
            fade_in_n, fade_out_n, fade_out_start
        );
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        float in_tail[4096];
        int16_t out_tail[4096];
        memcpy(in_tail, slice + pos, rem * sizeof(float));
        fsc_shape_encode_pcm16_f32_tail(
            in_tail, out_tail, rem, pos, m,
            scale, knee, headroom, inv_headroom,
            fade_in_n, fade_out_n, fade_out_start
        );
        memcpy(out_ptr + pos, out_tail, rem * sizeof(int16_t));
    }
    return m;
}

MUSE_API size_t muse_fascon_shape_and_encode_pcm16_f64(
    const double *samples_ptr,
    size_t n,
    int sample_rate,
    double silence_threshold,
    int lead_pad_ms,
    int tail_pad_ms,
    double target_rms_dbfs,
    double gain_db,
    double soft_knee,
    double ceiling,
    int fade_in_ms,
    int fade_out_ms,
    int16_t *out_ptr,
    size_t out_cap
) {
    if (!samples_ptr || !out_ptr || n == 0 || sample_rate <= 0 || out_cap == 0) {
        return 0;
    }
    size_t first = 0;
    while (first < n && fabs(samples_ptr[first]) < silence_threshold) {
        first++;
    }
    size_t last = n - 1u;
    while (last > first && fabs(samples_ptr[last]) < silence_threshold) {
        last--;
    }
    size_t start = 0, end = n;
    if (first < n) {
        size_t lead = round_ties_even_to_size((double)sample_rate * ((double)(lead_pad_ms < 0 ? 0 : lead_pad_ms) / 1000.0));
        size_t tail = round_ties_even_to_size((double)sample_rate * ((double)(tail_pad_ms < 0 ? 0 : tail_pad_ms) / 1000.0));
        start = (first > lead) ? (first - lead) : 0u;
        end = (last + 1u + tail < n) ? (last + 1u + tail) : n;
    }
    size_t m = end - start;
    if (m == 0 || m > out_cap) {
        return 0;
    }
    const double *slice = samples_ptr + start;
    fsc_RmsAccumState rms_st = {0.0, 0.0, 0u};
    size_t pos = 0;
    while (pos + 4096u <= m) {
        fsc_rms_accum_f64_4096(slice + pos, &rms_st);
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        double tail_buf[4096];
        memcpy(tail_buf, slice + pos, rem * sizeof(double));
        fsc_rms_accum_f64_tail(tail_buf, rem, &rms_st);
    }
    double rms = (rms_st.active_cnt > 0u)
        ? sqrt(rms_st.active_sum / (double)rms_st.active_cnt)
        : sqrt(rms_st.all_sum / (double)m);
    double target_rms = pow(10.0, (target_rms_dbfs + gain_db) / 20.0);
    double raw_scale = (rms > 1e-4) ? (target_rms / rms) : 1.0;
    double scale = fsc_clamp_f64(raw_scale, 0.35, 3.2);
    double knee = fsc_clamp_f64(soft_knee, 0.5, 0.88);
    double ceil_val = fsc_clamp_f64(ceiling, knee + 0.02, 0.96);
    double headroom = ceil_val - knee;
    double inv_headroom = 1.0 / headroom;
    size_t fi_cand = round_ties_even_to_size((double)sample_rate * ((double)(fade_in_ms < 0 ? 0 : fade_in_ms) / 1000.0));
    size_t fo_cand = round_ties_even_to_size((double)sample_rate * ((double)(fade_out_ms < 0 ? 0 : fade_out_ms) / 1000.0));
    size_t fade_in_n = (m / 3u < fi_cand) ? (m / 3u) : fi_cand;
    size_t fade_out_n = (m / 3u < fo_cand) ? (m / 3u) : fo_cand;
    size_t fade_out_start = (m > fade_out_n) ? (m - fade_out_n) : 0u;

    pos = 0;
    while (pos + 4096u <= m) {
        fsc_shape_encode_pcm16_f64_4096(
            slice + pos, out_ptr + pos, pos, m,
            scale, knee, headroom, inv_headroom,
            fade_in_n, fade_out_n, fade_out_start
        );
        pos += 4096u;
    }
    if (pos < m) {
        size_t rem = m - pos;
        double in_tail[4096];
        int16_t out_tail[4096];
        memcpy(in_tail, slice + pos, rem * sizeof(double));
        fsc_shape_encode_pcm16_f64_tail(
            in_tail, out_tail, rem, pos, m,
            scale, knee, headroom, inv_headroom,
            fade_in_n, fade_out_n, fade_out_start
        );
        memcpy(out_ptr + pos, out_tail, rem * sizeof(int16_t));
    }
    return m;
}

MUSE_API size_t muse_fascon_detect_adaptive_scene_cuts_f64(
    const double *scores_ptr,
    size_t n,
    double adaptive_ratio,
    double min_content_val,
    int window_width,
    int min_gap_frames,
    int32_t *out_frames,
    double *out_scores,
    double *out_ratios,
    size_t out_cap
) {
    if (!scores_ptr || !out_frames || !out_scores || !out_ratios || n < 2u || out_cap == 0) {
        return 0;
    }
    size_t win = (window_width > 1) ? (size_t)window_width : 1u;
    if (win > 64u) {
        win = 64u;
    }
    int64_t min_gap = (min_gap_frames > 1) ? (int64_t)min_gap_frames : 1;
    fsc_CutScanState st = {-min_gap};

    double halo_buf[4224];
    int32_t chunk_frames[4096];
    double chunk_scores[4096];
    double chunk_ratios[4096];
    size_t total_found = 0;

    size_t pos = 0;
    while (pos < n && total_found < out_cap) {
        size_t chunk_len = n - pos;
        if (chunk_len > 4096u) {
            chunk_len = 4096u;
        }
        size_t halo_lo = (pos > win) ? (pos - win) : 0u;
        size_t halo_hi = (pos + chunk_len + win < n) ? (pos + chunk_len + win) : n;
        size_t valid_len = halo_hi - halo_lo;
        memcpy(halo_buf, scores_ptr + halo_lo, valid_len * sizeof(double));
        size_t eval_start = pos - halo_lo;
        size_t eval_end = eval_start + chunk_len;

        size_t found = fsc_scene_cuts_chunk(
            halo_buf,
            valid_len,
            eval_start,
            eval_end,
            (int64_t)halo_lo,
            adaptive_ratio,
            min_content_val,
            win,
            min_gap,
            &st,
            chunk_frames,
            chunk_scores,
            chunk_ratios
        );
        for (size_t j = 0; j < found && total_found < out_cap; j++) {
            out_frames[total_found] = chunk_frames[j];
            out_scores[total_found] = chunk_scores[j];
            out_ratios[total_found] = chunk_ratios[j];
            total_found++;
        }
        pos += chunk_len;
    }
    return total_found;
}

/* ───── Pillar 2: True-SoA #[fast_math] Frame Telemetry Arena ───── */

MUSE_API uint64_t muse_fascon_frames_load(
    const double *rms_energy,
    const double *motion_score,
    const float *pitch_hz,
    const uint32_t *flags,
    size_t n
) {
    fsc_frames_clear();
    if (!rms_energy || !motion_score || !pitch_hz || !flags || n == 0) {
        return 0u;
    }
    size_t lim = (n > 65536u) ? 65536u : n;
    uint64_t loaded = 0u;
    for (size_t i = 0; i < lim; i++) {
        loaded += (uint64_t)fsc_frames_push(rms_energy[i], motion_score[i], pitch_hz[i], flags[i]);
    }
    return loaded;
}

MUSE_API uint64_t muse_fascon_frames_len(void) {
    return fsc_frames_len();
}

MUSE_API double muse_fascon_frames_total_energy(void) {
    return fsc_frames_total_energy();
}

MUSE_API double muse_fascon_frames_speech_energy(void) {
    return fsc_frames_speech_energy();
}

MUSE_API uint64_t muse_fascon_frames_speech_count(void) {
    return fsc_frames_speech_count();
}

MUSE_API uint64_t muse_fascon_frames_cut_count(void) {
    return fsc_frames_cut_count();
}

MUSE_API double muse_fascon_frames_peak_motion(void) {
    return fsc_frames_peak_motion();
}

MUSE_API void muse_fascon_frames_boost_speech_energy(double delta) {
    fsc_frames_boost_speech_energy(delta);
}

MUSE_API void muse_fascon_frames_reset_cut_motion(double val) {
    fsc_frames_reset_cut_motion(val);
}

/* ───── Pillar 3: `seq` Pipeline State Machine + ABA-Proof Scheduler + `bump_arena` DAG ───── */

MUSE_API void muse_fascon_jobs_clear(void) {
    fsc_job_clear();
}

MUSE_API uint32_t muse_fascon_job_submit(uint32_t ext_id, uint32_t priority, uint64_t initial_vruntime) {
    fsc_Id_jobs id = fsc_job_submit(ext_id, priority, initial_vruntime);
    return (uint32_t)id;
}

MUSE_API int32_t muse_fascon_job_advance(uint32_t raw_id, uint32_t signal) {
    return fsc_job_advance_safe((fsc_Id_jobs)raw_id, signal);
}

MUSE_API int32_t muse_fascon_job_free(uint32_t raw_id) {
    return fsc_job_free_safe((fsc_Id_jobs)raw_id);
}

MUSE_API int32_t muse_fascon_job_inspect(
    uint32_t raw_id,
    uint32_t *out_ext_id,
    uint64_t *out_vruntime,
    uint32_t *out_priority,
    uint8_t *out_state,
    uint8_t *out_step,
    uint32_t *out_progress_pct,
    uint32_t *out_frames_done,
    uint32_t *out_error_code
) {
    fsc_JobSnapshot snap;
    memset(&snap, 0, sizeof(snap));
    int32_t rc = fsc_job_inspect((fsc_Id_jobs)raw_id, &snap);
    if (rc != 1) {
        return rc;
    }
    if (out_ext_id) *out_ext_id = snap.ext_id;
    if (out_vruntime) *out_vruntime = snap.vruntime;
    if (out_priority) *out_priority = snap.priority;
    if (out_state) *out_state = snap.state;
    if (out_step) *out_step = snap.step;
    if (out_progress_pct) *out_progress_pct = snap.progress_pct;
    if (out_frames_done) *out_frames_done = snap.frames_done;
    if (out_error_code) *out_error_code = snap.error_code;
    return 1;
}

MUSE_API int32_t muse_fascon_job_set_frames_done(uint32_t raw_id, uint32_t frames) {
    return fsc_job_set_frames_done((fsc_Id_jobs)raw_id, frames);
}

MUSE_API int32_t muse_fascon_job_set_vruntime(uint32_t raw_id, uint64_t vr) {
    return fsc_job_set_vruntime((fsc_Id_jobs)raw_id, vr);
}

MUSE_API uint32_t muse_fascon_job_pick_next_queued(void) {
    return (uint32_t)fsc_job_pick_next_queued();
}

MUSE_API uint32_t muse_fascon_job_pick_next_running(void) {
    return (uint32_t)fsc_job_pick_next_running();
}

MUSE_API void muse_fascon_job_charge_running_vruntime(uint64_t delta) {
    fsc_job_charge_running_vruntime(delta);
}

MUSE_API uint64_t muse_fascon_jobs_len(void) {
    return fsc_job_len();
}

MUSE_API uint64_t muse_fascon_jobs_count_queued(void) {
    return fsc_job_count_queued();
}

MUSE_API uint64_t muse_fascon_jobs_count_running(void) {
    return fsc_job_count_running();
}

MUSE_API uint64_t muse_fascon_jobs_count_done(void) {
    return fsc_job_count_done();
}

MUSE_API uint64_t muse_fascon_jobs_count_failed(void) {
    return fsc_job_count_failed();
}

MUSE_API int32_t muse_fascon_dag_validate(
    uint32_t node_count,
    const uint32_t *edge_from,
    const uint32_t *edge_to,
    uint32_t edge_count
) {
    if (node_count == 0u || node_count > 256u || edge_count > 512u) {
        return -2;
    }
    uint32_t from_buf[512];
    uint32_t to_buf[512];
    memset(from_buf, 0, sizeof(from_buf));
    memset(to_buf, 0, sizeof(to_buf));
    if (edge_count > 0u) {
        if (!edge_from || !edge_to) {
            return -2;
        }
        memcpy(from_buf, edge_from, (size_t)edge_count * sizeof(uint32_t));
        memcpy(to_buf, edge_to, (size_t)edge_count * sizeof(uint32_t));
    }
    return fsc_dag_validate_graph(node_count, from_buf, to_buf, edge_count);
}

/* ───── Phase 2 Deepening Exports (ABI v10003) ───── */

MUSE_API size_t muse_fascon_sidechain_duck_mix_f64(
    const double *voice_ptr,
    const double *bgm_ptr,
    size_t n,
    double voice_gain,
    double base_gain,
    double duck_gain,
    double threshold,
    double atk_coeff,
    double rel_coeff,
    double ceiling,
    double *out_ptr
) {
    if (!voice_ptr || !bgm_ptr || !out_ptr || n == 0u) {
        return 0u;
    }
    fsc_DuckEnvState st = {0.0};
    size_t pos = 0u;
    while (pos + 4096u <= n) {
        fsc_sidechain_duck_mix_block_4096(
            voice_ptr + pos, bgm_ptr + pos, out_ptr + pos, &st,
            voice_gain, base_gain, duck_gain, threshold, atk_coeff, rel_coeff, ceiling
        );
        pos += 4096u;
    }
    if (pos < n) {
        double v_buf[4096];
        double b_buf[4096];
        double o_buf[4096];
        size_t rem = n - pos;
        memset(v_buf, 0, sizeof(v_buf));
        memset(b_buf, 0, sizeof(b_buf));
        memcpy(v_buf, voice_ptr + pos, rem * sizeof(double));
        memcpy(b_buf, bgm_ptr + pos, rem * sizeof(double));
        fsc_sidechain_duck_mix_block_tail(
            v_buf, b_buf, o_buf, rem, &st,
            voice_gain, base_gain, duck_gain, threshold, atk_coeff, rel_coeff, ceiling
        );
        memcpy(out_ptr + pos, o_buf, rem * sizeof(double));
    }
    return n;
}

static double hist_percentile_u8(const uint32_t hist[256], size_t n, double q) {
    if (n == 0u) return 0.0;
    if (n == 1u) {
        for (int i = 0; i < 256; i++) {
            if (hist[i] > 0u) return (double)i;
        }
        return 0.0;
    }
    double rank = (q / 100.0) * (double)(n - 1u);
    size_t lo = (size_t)floor(rank);
    size_t hi = (size_t)ceil(rank);
    double frac = rank - (double)lo;
    size_t cum = 0u;
    int v_lo = 0, v_hi = 0;
    int found_lo = 0, found_hi = 0;
    for (int i = 0; i < 256; i++) {
        cum += (size_t)hist[i];
        if (!found_lo && cum > lo) {
            v_lo = i;
            found_lo = 1;
        }
        if (!found_hi && cum > hi) {
            v_hi = i;
            found_hi = 1;
            break;
        }
    }
    return (double)v_lo + frac * (double)(v_hi - v_lo);
}

MUSE_API int muse_fascon_frame_luma_diagnostics_u8(
    const uint8_t *gray_ptr,
    size_t n,
    double *out_mean,
    double *out_std,
    double *out_p05,
    double *out_p50,
    double *out_p95,
    double *out_shadow_frac,
    double *out_highlight_frac
) {
    if (!gray_ptr || n == 0u) {
        return -1;
    }
    uint32_t hist[256];
    memset(hist, 0, sizeof(hist));
    fsc_LumaStatsState st = {0u, 0u, 0u, 0u};
    size_t pos = 0u;
    while (pos + 4096u <= n) {
        fsc_frame_luma_stats_4096(gray_ptr + pos, hist, &st);
        pos += 4096u;
    }
    if (pos < n) {
        uint8_t tail_buf[4096];
        size_t rem = n - pos;
        memset(tail_buf, 0, sizeof(tail_buf));
        memcpy(tail_buf, gray_ptr + pos, rem);
        fsc_frame_luma_stats_tail(tail_buf, rem, hist, &st);
    }
    double dn = (double)n;
    double mean = (double)st.sum / dn;
    double var = ((double)st.sum_sq / dn) - (mean * mean);
    if (var < 0.0) var = 0.0;
    if (out_mean) *out_mean = mean;
    if (out_std) *out_std = sqrt(var);
    if (out_p05) *out_p05 = hist_percentile_u8(hist, n, 5.0);
    if (out_p50) *out_p50 = hist_percentile_u8(hist, n, 50.0);
    if (out_p95) *out_p95 = hist_percentile_u8(hist, n, 95.0);
    if (out_shadow_frac) *out_shadow_frac = (double)st.dark_cnt / dn;
    if (out_highlight_frac) *out_highlight_frac = (double)st.hi_cnt / dn;
    return 0;
}

static float cosine_pair_f32(const float *q, const float *row, size_t dim) {
    fsc_VecDotAccum acc = {0.0f, 0.0f, 0.0f};
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        fsc_vec_dot_norm_256(q + pos, row + pos, &acc);
        pos += 256u;
    }
    if (pos < dim) {
        float qb[256];
        float rb[256];
        size_t rem = dim - pos;
        memset(qb, 0, sizeof(qb));
        memset(rb, 0, sizeof(rb));
        memcpy(qb, q + pos, rem * sizeof(float));
        memcpy(rb, row + pos, rem * sizeof(float));
        fsc_vec_dot_norm_tail(qb, rb, rem, &acc);
    }
    double denom = sqrt((double)acc.norm_a * (double)acc.norm_b);
    if (denom <= 1e-12) return 0.0f;
    return (float)((double)acc.dot / denom);
}

MUSE_API size_t muse_fascon_cosine_batch_f32(
    const float *query_ptr,
    const float *matrix_ptr,
    size_t n_rows,
    size_t dim,
    float *out_scores
) {
    if (!query_ptr || !matrix_ptr || !out_scores || n_rows == 0u || dim == 0u) {
        return 0u;
    }
    for (size_t r = 0u; r < n_rows; r++) {
        out_scores[r] = cosine_pair_f32(query_ptr, matrix_ptr + r * dim, dim);
    }
    return n_rows;
}

MUSE_API size_t muse_fascon_cosine_topk_f32(
    const float *query_ptr,
    const float *matrix_ptr,
    size_t n_rows,
    size_t dim,
    size_t k,
    uint32_t *out_indices,
    float *out_scores
) {
    if (!query_ptr || !matrix_ptr || !out_indices || !out_scores || n_rows == 0u || dim == 0u || k == 0u) {
        return 0u;
    }
    size_t lim = (k < n_rows) ? k : n_rows;
    size_t count = 0u;
    for (size_t r = 0u; r < n_rows; r++) {
        float score = cosine_pair_f32(query_ptr, matrix_ptr + r * dim, dim);
        if (count < lim) {
            size_t pos = count++;
            while (pos > 0u && score > out_scores[pos - 1u]) {
                out_scores[pos] = out_scores[pos - 1u];
                out_indices[pos] = out_indices[pos - 1u];
                pos--;
            }
            out_scores[pos] = score;
            out_indices[pos] = (uint32_t)r;
        } else if (score > out_scores[lim - 1u]) {
            size_t pos = lim - 1u;
            while (pos > 0u && score > out_scores[pos - 1u]) {
                out_scores[pos] = out_scores[pos - 1u];
                out_indices[pos] = out_indices[pos - 1u];
                pos--;
            }
            out_scores[pos] = score;
            out_indices[pos] = (uint32_t)r;
        }
    }
    return count;
}

MUSE_API int32_t muse_fascon_kg_bfs_distances(
    uint32_t node_count,
    uint32_t source_idx,
    const uint32_t *edge_from,
    const uint32_t *edge_to,
    uint32_t edge_count,
    int32_t *out_dist
) {
    if (node_count == 0u || node_count > 256u || source_idx >= node_count || edge_count > 2048u || !out_dist) {
        return -2;
    }
    uint32_t from_buf[2048];
    uint32_t to_buf[2048];
    int32_t dist_buf[256];
    memset(from_buf, 0, sizeof(from_buf));
    memset(to_buf, 0, sizeof(to_buf));
    for (size_t i = 0u; i < 256u; i++) dist_buf[i] = -1;
    if (edge_count > 0u) {
        if (!edge_from || !edge_to) return -2;
        memcpy(from_buf, edge_from, (size_t)edge_count * sizeof(uint32_t));
        memcpy(to_buf, edge_to, (size_t)edge_count * sizeof(uint32_t));
    }
    int32_t reachable = fsc_kg_bfs_shortest_hops(node_count, source_idx, from_buf, to_buf, edge_count, dist_buf);
    if (reachable >= 0) {
        memcpy(out_dist, dist_buf, (size_t)node_count * sizeof(int32_t));
    }
    return reachable;
}

/* ───── Phase 3 Full Optimization Exports (ABI v10004) ───── */

MUSE_API int muse_fascon_audio_loudness_stats_f64(
    const double *samples_ptr,
    size_t n,
    double target_rms_dbfs,
    double ceiling,
    double *out_all_rms_dbfs,
    double *out_active_rms_dbfs,
    double *out_peak_abs,
    double *out_peak_dbfs,
    double *out_dc_offset,
    double *out_active_ratio,
    uint64_t *out_clip_count,
    double *out_recommended_gain
) {
    if (!samples_ptr || n == 0u) {
        return -1;
    }
    fsc_LoudnessScanState st = {0.0, 0.0, 0.0, 0.0, 0u, 0u};
    size_t pos = 0u;
    while (pos + 4096u <= n) {
        fsc_audio_loudness_scan_4096(samples_ptr + pos, &st);
        pos += 4096u;
    }
    if (pos < n) {
        double tail[4096];
        size_t rem = n - pos;
        memset(tail, 0, sizeof(tail));
        memcpy(tail, samples_ptr + pos, rem * sizeof(double));
        fsc_audio_loudness_scan_tail(tail, rem, &st);
    }
    double dn = (double)n;
    double all_rms = sqrt(st.all_sum_sq / dn);
    double active_rms = (st.active_cnt > 0u) ? sqrt(st.active_sum_sq / (double)st.active_cnt) : all_rms;
    double all_db = (all_rms > 1e-12) ? (20.0 * log10(all_rms)) : -120.0;
    double act_db = (active_rms > 1e-12) ? (20.0 * log10(active_rms)) : -120.0;
    double pk_db = (st.peak_abs > 1e-12) ? (20.0 * log10(st.peak_abs)) : -120.0;
    double target_lin = pow(10.0, target_rms_dbfs / 20.0);
    double gain = (active_rms > 1e-6) ? (target_lin / active_rms) : 1.0;
    if (ceiling > 0.0 && st.peak_abs > 1e-6) {
        double max_safe = ceiling / st.peak_abs;
        if (gain > max_safe) gain = max_safe;
    }
    if (gain < 0.05) gain = 0.05;
    if (gain > 16.0) gain = 16.0;
    if (out_all_rms_dbfs) *out_all_rms_dbfs = all_db;
    if (out_active_rms_dbfs) *out_active_rms_dbfs = act_db;
    if (out_peak_abs) *out_peak_abs = st.peak_abs;
    if (out_peak_dbfs) *out_peak_dbfs = pk_db;
    if (out_dc_offset) *out_dc_offset = st.sum_val / dn;
    if (out_active_ratio) *out_active_ratio = (double)st.active_cnt / dn;
    if (out_clip_count) *out_clip_count = st.clip_cnt;
    if (out_recommended_gain) *out_recommended_gain = gain;
    return 0;
}

static inline int reflect101_idx(int idx, int lim) {
    if (lim <= 1) return 0;
    if (idx < 0) return -idx;
    if (idx >= lim) return 2 * lim - 2 - idx;
    return idx;
}

MUSE_API int muse_fascon_laplacian_var_u8(
    const uint8_t *gray_ptr,
    size_t height,
    size_t width,
    double *out_variance,
    double *out_mean
) {
    if (!gray_ptr || height < 3u || width < 3u) {
        return -1;
    }
    fsc_LaplacianAccumState st = {0, 0};
    int h = (int)height;
    int w = (int)width;

    /* Interior rows (1..h-2), interior columns (1..w-2): zero-bounds-check Fascon blocks */
    size_t inner_w = width - 2u;
    for (size_t r = 1u; r < height - 1u; r++) {
        const uint8_t *row_u = gray_ptr + (r - 1u) * width + 1u;
        const uint8_t *row_m = gray_ptr + r * width;
        const uint8_t *row_d = gray_ptr + (r + 1u) * width + 1u;
        size_t c = 0u;
        while (c + 2048u <= inner_w) {
            fsc_laplacian_interior_2048(
                row_u + c,
                row_m + c,
                row_m + c + 1u,
                row_m + c + 2u,
                row_d + c,
                &st
            );
            c += 2048u;
        }
        if (c < inner_w) {
            uint8_t bu[2048], bl[2048], bc[2048], br[2048], bd[2048];
            size_t rem = inner_w - c;
            memcpy(bu, row_u + c, rem);
            memcpy(bl, row_m + c, rem);
            memcpy(bc, row_m + c + 1u, rem);
            memcpy(br, row_m + c + 2u, rem);
            memcpy(bd, row_d + c, rem);
            fsc_laplacian_interior_tail(bu, bl, bc, br, bd, rem, &st);
        }
        /* Left & right border pixels of interior row r (OpenCV BORDER_REFLECT_101) */
        int c0 = (int)row_m[0];
        int lap0 = (int)gray_ptr[(r - 1u) * width] + (int)gray_ptr[(r + 1u) * width]
                   + 2 * (int)row_m[1] - 4 * c0;
        st.sum += (int64_t)lap0;
        st.sum_sq += (int64_t)lap0 * (int64_t)lap0;

        int cw = (int)row_m[width - 1u];
        int lapw = (int)gray_ptr[(r - 1u) * width + (width - 1u)]
                   + (int)gray_ptr[(r + 1u) * width + (width - 1u)]
                   + 2 * (int)row_m[width - 2u] - 4 * cw;
        st.sum += (int64_t)lapw;
        st.sum_sq += (int64_t)lapw * (int64_t)lapw;
    }

    /* Top (r=0) and bottom (r=h-1) border rows with exact BORDER_REFLECT_101 */
    const int border_rows[2] = {0, h - 1};
    for (int bi = 0; bi < 2; bi++) {
        int r = border_rows[bi];
        int ru = reflect101_idx(r - 1, h);
        int rd = reflect101_idx(r + 1, h);
        for (int c = 0; c < w; c++) {
            int cl = reflect101_idx(c - 1, w);
            int cr = reflect101_idx(c + 1, w);
            int lap = (int)gray_ptr[(size_t)ru * width + (size_t)c]
                      + (int)gray_ptr[(size_t)rd * width + (size_t)c]
                      + (int)gray_ptr[(size_t)r * width + (size_t)cl]
                      + (int)gray_ptr[(size_t)r * width + (size_t)cr]
                      - 4 * (int)gray_ptr[(size_t)r * width + (size_t)c];
            st.sum += (int64_t)lap;
            st.sum_sq += (int64_t)lap * (int64_t)lap;
        }
    }

    double dn = (double)(height * width);
    double mean = (double)st.sum / dn;
    double var = ((double)st.sum_sq / dn) - (mean * mean);
    if (var < 0.0) var = 0.0;
    if (out_mean) *out_mean = mean;
    if (out_variance) *out_variance = var;
    return 0;
}

MUSE_API int muse_fascon_frame_diff_u8(
    const uint8_t *a_ptr,
    const uint8_t *b_ptr,
    size_t n,
    uint8_t change_thresh,
    double *out_mad,
    double *out_mean_luma_delta,
    double *out_changed_fraction
) {
    if (!a_ptr || !b_ptr || n == 0u) {
        return -1;
    }
    fsc_FrameDiffState st = {0u, 0u, 0u, 0u};
    size_t pos = 0u;
    while (pos + 4096u <= n) {
        fsc_frame_diff_4096(a_ptr + pos, b_ptr + pos, change_thresh, &st);
        pos += 4096u;
    }
    if (pos < n) {
        uint8_t ta[4096], tb[4096];
        size_t rem = n - pos;
        memset(ta, 0, sizeof(ta));
        memset(tb, 0, sizeof(tb));
        memcpy(ta, a_ptr + pos, rem);
        memcpy(tb, b_ptr + pos, rem);
        fsc_frame_diff_tail(ta, tb, rem, change_thresh, &st);
    }
    double dn = (double)n;
    if (out_mad) *out_mad = (double)st.sum_abs_diff / dn;
    if (out_mean_luma_delta) *out_mean_luma_delta = fabs(((double)st.sum_a - (double)st.sum_b) / dn);
    if (out_changed_fraction) *out_changed_fraction = (double)st.changed_cnt / dn;
    return 0;
}

MUSE_API size_t muse_fascon_rrf_fuse_topk_f32(
    const float *vec_scores,
    const float *lex_scores,
    const float *rec_scores,
    const uint32_t *ranks,
    size_t n,
    float alpha,
    float beta,
    float gamma,
    float rrf_w,
    float rrf_k,
    size_t k,
    uint32_t *out_indices,
    float *out_scores
) {
    if (!vec_scores || !lex_scores || !rec_scores || !ranks || !out_indices || !out_scores || n == 0u || k == 0u) {
        return 0u;
    }
    size_t lim = (k < n) ? k : n;
    size_t count = 0u;
    float chunk_out[256];
    size_t pos = 0u;
    while (pos < n) {
        size_t rem = n - pos;
        size_t take = (rem >= 256u) ? 256u : rem;
        if (take == 256u) {
            fsc_rrf_fuse_block_256(
                vec_scores + pos, lex_scores + pos, rec_scores + pos, ranks + pos,
                alpha, beta, gamma, rrf_w, rrf_k, chunk_out
            );
        } else {
            float bv[256], bl[256], br[256];
            uint32_t brk[256];
            memset(bv, 0, sizeof(bv));
            memset(bl, 0, sizeof(bl));
            memset(br, 0, sizeof(br));
            memset(brk, 0, sizeof(brk));
            memcpy(bv, vec_scores + pos, take * sizeof(float));
            memcpy(bl, lex_scores + pos, take * sizeof(float));
            memcpy(br, rec_scores + pos, take * sizeof(float));
            memcpy(brk, ranks + pos, take * sizeof(uint32_t));
            fsc_rrf_fuse_tail(bv, bl, br, brk, take, alpha, beta, gamma, rrf_w, rrf_k, chunk_out);
        }
        for (size_t j = 0u; j < take; j++) {
            float sc = chunk_out[j];
            uint32_t idx = (uint32_t)(pos + j);
            if (count < lim) {
                size_t p = count++;
                while (p > 0u && sc > out_scores[p - 1u]) {
                    out_scores[p] = out_scores[p - 1u];
                    out_indices[p] = out_indices[p - 1u];
                    p--;
                }
                out_scores[p] = sc;
                out_indices[p] = idx;
            } else if (sc > out_scores[lim - 1u]) {
                size_t p = lim - 1u;
                while (p > 0u && sc > out_scores[p - 1u]) {
                    out_scores[p] = out_scores[p - 1u];
                    out_indices[p] = out_indices[p - 1u];
                    p--;
                }
                out_scores[p] = sc;
                out_indices[p] = idx;
            }
        }
        pos += take;
    }
    return count;
}

MUSE_API size_t muse_fascon_simhash_near_dups_u64(
    const uint64_t *fps_ptr,
    size_t n,
    uint8_t max_hamming,
    uint32_t *out_left,
    uint32_t *out_right,
    uint8_t *out_dist,
    size_t max_pairs
) {
    if (!fps_ptr || !out_left || !out_right || !out_dist || n < 2u || max_pairs == 0u) {
        return 0u;
    }
    size_t found = 0u;
    uint8_t dists[256];
    for (size_t i = 0u; i + 1u < n && found < max_pairs; i++) {
        uint64_t q = fps_ptr[i];
        size_t j = i + 1u;
        while (j < n && found < max_pairs) {
            size_t rem = n - j;
            size_t take = (rem >= 256u) ? 256u : rem;
            if (take == 256u) {
                fsc_simhash_hamming_256(q, fps_ptr + j, dists);
            } else {
                uint64_t buf[256];
                memset(buf, 0, sizeof(buf));
                memcpy(buf, fps_ptr + j, take * sizeof(uint64_t));
                fsc_simhash_hamming_tail(q, buf, take, dists);
            }
            for (size_t k = 0u; k < take; k++) {
                if (dists[k] <= max_hamming) {
                    out_left[found] = (uint32_t)i;
                    out_right[found] = (uint32_t)(j + k);
                    out_dist[found] = dists[k];
                    found++;
                    if (found >= max_pairs) break;
                }
            }
            j += take;
        }
    }
    return found;
}

/* ───── Phase 4 Extreme Optimization Exports (ABI v10005, Pillars 14-19) ───── */

#ifndef MUSE_TWO_PI
#define MUSE_TWO_PI 6.283185307179586476925286766559
#endif

/* Pillar 14: Opportunity Radar Dual-SimHash SWAR Pre-Filter */
MUSE_API size_t muse_fascon_simhash_query_dual_u64(
    uint64_t query_title_fp,
    uint64_t query_body_fp,
    const uint64_t *title_fps,
    const uint64_t *body_fps,
    size_t n,
    uint8_t max_title_hamming,
    uint8_t max_body_hamming,
    uint32_t *out_indices,
    uint8_t *out_title_dist,
    uint8_t *out_body_dist,
    size_t max_matches
) {
    if (!title_fps || !body_fps || !out_indices || !out_title_dist || !out_body_dist || n == 0u || max_matches == 0u) {
        return 0u;
    }
    size_t found = 0u;
    size_t pos = 0u;
    uint8_t td[256];
    uint8_t bd[256];
    while (pos < n && found < max_matches) {
        size_t rem = n - pos;
        size_t take = (rem >= 256u) ? 256u : rem;
        if (take == 256u) {
            fsc_simhash_hamming_256(query_title_fp, title_fps + pos, td);
            fsc_simhash_hamming_256(query_body_fp, body_fps + pos, bd);
        } else {
            uint64_t tb[256];
            uint64_t bb[256];
            memset(tb, 0, sizeof(tb));
            memset(bb, 0, sizeof(bb));
            memcpy(tb, title_fps + pos, take * sizeof(uint64_t));
            memcpy(bb, body_fps + pos, take * sizeof(uint64_t));
            fsc_simhash_hamming_tail(query_title_fp, tb, take, td);
            fsc_simhash_hamming_tail(query_body_fp, bb, take, bd);
        }
        for (size_t k = 0u; k < take; k++) {
            if (td[k] <= max_title_hamming || bd[k] <= max_body_hamming) {
                out_indices[found] = (uint32_t)(pos + k);
                out_title_dist[found] = td[k];
                out_body_dist[found] = bd[k];
                found++;
                if (found >= max_matches) break;
            }
        }
        pos += take;
    }
    return found;
}

/* Pillar 15: L1-Cache Sliding-Window Median + MAD Highlight Scorer */
MUSE_API int muse_fascon_score_audio_windows_f64(
    const double *rms_db,
    const double *shout_scores,
    const double *band_energy_db,
    size_t n,
    size_t baseline_seconds,
    double *out_loudness,
    double *out_transition,
    double *out_band_prominence,
    double *out_score
) {
    if (!rms_db || !out_loudness || !out_transition || !out_band_prominence || !out_score ||
        n == 0u || baseline_seconds < 10u || baseline_seconds > 600u) {
        return -1;
    }
    double rms_win[600];
    double band_win[600];
    size_t rms_len = 0u;
    size_t band_len = 0u;
    double med_mad[2];
    const int has_shout = (shout_scores != NULL);
    const int has_band = (band_energy_db != NULL);

    for (size_t i = 0u; i < n; i++) {
        if (i > 0u) {
            if (i > baseline_seconds) {
                rms_len = fsc_win600_remove(rms_win, rms_len, rms_db[i - baseline_seconds - 1u]);
            }
            rms_len = fsc_win600_insert(rms_win, rms_len, rms_db[i - 1u]);
            if (has_band) {
                if (i > baseline_seconds) {
                    band_len = fsc_win600_remove(band_win, band_len, band_energy_db[i - baseline_seconds - 1u]);
                }
                band_len = fsc_win600_insert(band_win, band_len, band_energy_db[i - 1u]);
            }
        }

        double level = rms_db[i];
        double loudness = 0.0;
        double transition = 0.0;
        if (rms_len >= 3u) {
            fsc_win600_median_mad(rms_win, rms_len, med_mad);
            loudness = fsc_highlight_score_clamp(level, med_mad[0], med_mad[1]);
            double tr = (level - rms_db[i - 1u] - 2.0) / 12.0;
            if (tr < 0.0) tr = 0.0;
            else if (tr > 1.0) tr = 1.0;
            transition = tr;
        }

        double band_prom = 0.0;
        if (has_band && band_len >= 3u) {
            fsc_win600_median_mad(band_win, band_len, med_mad);
            band_prom = fsc_highlight_score_clamp(band_energy_db[i], med_mad[0], med_mad[1]);
        }

        double base_score = has_shout
            ? (0.60 * loudness + 0.20 * transition + 0.20 * shout_scores[i])
            : (0.75 * loudness + 0.25 * transition);
        double score = has_band ? (0.85 * base_score + 0.15 * band_prom) : base_score;

        out_loudness[i] = loudness;
        out_transition[i] = transition;
        out_band_prominence[i] = band_prom;
        out_score[i] = score;
    }
    return 0;
}

/* Pillar 16a: Fused Single-Pass Harmonic Ambient Mono PCM16 Synth (Coupled-Form Phasor Oscillators) */
MUSE_API size_t muse_fascon_synth_harmonic_ambient_i16(
    size_t n_samples,
    int sample_rate,
    double duration_sec,
    double f0,
    double f1,
    double f2,
    double f3,
    int16_t *out_pcm
) {
    if (!out_pcm || n_samples == 0u || sample_rate <= 0) {
        return 0u;
    }
    const double inv_sr = 1.0 / (double)sample_rate;
    const double fade_out_start = duration_sec - 1.0;
    const double dw[6] = {
        MUSE_TWO_PI * f0 * inv_sr,
        MUSE_TWO_PI * f1 * inv_sr,
        MUSE_TWO_PI * f2 * inv_sr,
        MUSE_TWO_PI * f3 * inv_sr,
        MUSE_TWO_PI * 0.25 * inv_sr,
        MUSE_TWO_PI * 0.5 * inv_sr,
    };
    const double ph0[6] = {0.0, 0.4, 0.9, 0.0, 0.0, 0.0};
    double dcos[6], dsin[6], s[6], c[6];
    for (int k = 0; k < 6; k++) {
        dcos[k] = cos(dw[k]);
        dsin[k] = sin(dw[k]);
    }
    for (size_t i = 0u; i < n_samples; i++) {
        if ((i & 4095u) == 0u) {
            double di = (double)i;
            for (int k = 0; k < 6; k++) {
                double ang = dw[k] * di + ph0[k];
                s[k] = sin(ang);
                c[k] = cos(ang);
            }
        }
        double t = (double)i * inv_sr;
        double env = 1.0;
        if (t < 0.8) {
            env = t / 0.8;
        } else if (t > fade_out_start) {
            env = duration_sec - t;
            if (env < 0.0) env = 0.0;
        }
        double swell = 0.72 + 0.28 * s[4];
        double val = 0.34 * s[0]
            + 0.26 * s[1]
            + 0.22 * s[2]
            + 0.14 * s[3] * (0.5 + 0.5 * s[5]);
        out_pcm[i] = fsc_clamp_pcm16_bounds(val * env * swell * 0.55, -1.0, 1.0);
        for (int k = 0; k < 6; k++) {
            double ns = s[k] * dcos[k] + c[k] * dsin[k];
            double nc = c[k] * dcos[k] - s[k] * dsin[k];
            s[k] = ns;
            c[k] = nc;
        }
    }
    return n_samples;
}

/* Pillar 16b: Fused Single-Pass Stereo Ambient Bed PCM16 Synth (Coupled-Form Phasor Oscillators) */
MUSE_API size_t muse_fascon_synth_ambient_bed_i16(
    size_t n_samples,
    int sample_rate,
    const double *freqs,
    size_t n_freqs,
    size_t fade_samples,
    int16_t *out_stereo_pcm
) {
    if (!out_stereo_pcm || !freqs || n_samples == 0u || n_freqs == 0u || sample_rate <= 0) {
        return 0u;
    }
    const size_t nf = (n_freqs > 16u) ? 16u : n_freqs;
    const double inv_sr = 1.0 / (double)sample_rate;
    double amps[16];
    double dwl[16], dwr[16], phl[16], phr[16];
    double dcl[16], dsl[16], dcr[16], dsr[16];
    double sl[16], cl[16], sr[16], cr[16];
    for (size_t k = 0u; k < nf; k++) {
        amps[k] = 0.16 / (1.0 + (double)k * 0.25);
        dwl[k] = MUSE_TWO_PI * freqs[k] * inv_sr;
        dwr[k] = MUSE_TWO_PI * (freqs[k] * 1.003) * inv_sr;
        phl[k] = (double)k * 0.4;
        phr[k] = (double)k * 0.7;
        dcl[k] = cos(dwl[k]);
        dsl[k] = sin(dwl[k]);
        dcr[k] = cos(dwr[k]);
        dsr[k] = sin(dwr[k]);
    }
    const double dw_lfo = MUSE_TWO_PI * 0.14 * inv_sr;
    const double dc_lfo = cos(dw_lfo);
    const double ds_lfo = sin(dw_lfo);
    double s_lfo = 0.0, c_lfo = 1.0;

    const double fade_denom = (fade_samples > 1u) ? (double)(fade_samples - 1u) : 1.0;
    const size_t fade_out_idx = (fade_samples < n_samples) ? (n_samples - fade_samples) : 0u;

    for (size_t i = 0u; i < n_samples; i++) {
        if ((i & 4095u) == 0u) {
            double di = (double)i;
            double ang_lfo = dw_lfo * di;
            s_lfo = sin(ang_lfo);
            c_lfo = cos(ang_lfo);
            for (size_t k = 0u; k < nf; k++) {
                double al = dwl[k] * di + phl[k];
                double ar = dwr[k] * di + phr[k];
                sl[k] = sin(al);
                cl[k] = cos(al);
                sr[k] = sin(ar);
                cr[k] = cos(ar);
            }
        }
        double lfo = 0.78 + 0.22 * s_lfo;
        double env = 1.0;
        if (fade_samples > 0u) {
            if (i < fade_samples) {
                env = (fade_samples > 1u) ? ((double)i / fade_denom) : 0.0;
            } else if (i >= fade_out_idx) {
                env = (fade_samples > 1u) ? ((double)(n_samples - 1u - i) / fade_denom) : 0.0;
            }
        }
        double lv = 0.0;
        double rv = 0.0;
        for (size_t k = 0u; k < nf; k++) {
            lv += amps[k] * sl[k];
            rv += amps[k] * sr[k];
            double nsl = sl[k] * dcl[k] + cl[k] * dsl[k];
            double ncl = cl[k] * dcl[k] - sl[k] * dsl[k];
            sl[k] = nsl;
            cl[k] = ncl;
            double nsr = sr[k] * dcr[k] + cr[k] * dsr[k];
            double ncr = cr[k] * dcr[k] - sr[k] * dsr[k];
            sr[k] = nsr;
            cr[k] = ncr;
        }
        double ns_lfo = s_lfo * dc_lfo + c_lfo * ds_lfo;
        double nc_lfo = c_lfo * dc_lfo - s_lfo * ds_lfo;
        s_lfo = ns_lfo;
        c_lfo = nc_lfo;

        double scale = lfo * env * 32767.0;
        out_stereo_pcm[i * 2u] = fsc_clamp_pcm16_int(lv * scale);
        out_stereo_pcm[i * 2u + 1u] = fsc_clamp_pcm16_int(rv * scale);
    }
    return n_samples;
}

/* Pillar 16c: Fused Single-Pass Vitality Movement Synth + RMS/Peak/32-Bin Envelope (Phasor Oscillators) */
MUSE_API size_t muse_fascon_synth_movement_i16(
    size_t n_samples,
    int sample_rate,
    double f0,
    const double *ratios,
    size_t n_ratios,
    int phase_seed,
    size_t fade_n,
    int16_t *out_stereo_pcm,
    double *out_rms_dbfs,
    double *out_peak,
    double *out_env_bins32
) {
    if (!out_stereo_pcm || !ratios || !out_rms_dbfs || !out_peak || !out_env_bins32 ||
        n_samples == 0u || n_ratios == 0u || sample_rate <= 0) {
        return 0u;
    }
    const double inv_sr = 1.0 / (double)sample_rate;
    const size_t seg_len = (n_samples / n_ratios > 0u) ? (n_samples / n_ratios) : 1u;
    const size_t bin_size = (n_samples / 32u > 0u) ? (n_samples / 32u) : 1u;
    const double dw_br = MUSE_TWO_PI * 0.65 * inv_sr;
    const double dw_sub = MUSE_TWO_PI * (f0 * 0.5) * inv_sr;
    const double dc_br = cos(dw_br), ds_br = sin(dw_br);
    const double dc_sub = cos(dw_sub), ds_sub = sin(dw_sub);
    const double pseed_d = (double)phase_seed;
    const double inv_fade = (fade_n > 0u) ? (1.0 / (double)fade_n) : 0.0;
    const size_t tail_start = (fade_n < n_samples) ? (n_samples - fade_n) : 0u;
    const size_t seed_off = (size_t)((phase_seed % (int)n_ratios + (int)n_ratios) % (int)n_ratios);
    const double cos_012 = cos(0.12), sin_012 = sin(0.12);
    const double cos_030 = cos(0.3), sin_030 = sin(0.3);
    const double cos_065 = cos(0.65), sin_065 = sin(0.65);

    for (size_t b = 0u; b < 32u; b++) {
        out_env_bins32[b] = 0.0;
    }
    double sq_sum = 0.0;
    double peak_val = 0.0;

    size_t cur_seg = (size_t)-1;
    double dw_l = 0.0, dw_r = 0.0, dw_15 = 0.0;
    double dc_l = 1.0, ds_l = 0.0, dc_r = 1.0, ds_r = 0.0, dc_15 = 1.0, ds_15 = 0.0;
    double s_l = 0.0, c_l = 1.0, s_r = 0.0, c_r = 1.0, s_15 = 0.0, c_15 = 1.0;
    double s_br = 0.0, c_br = 1.0, s_sub = 0.0, c_sub = 1.0;

    for (size_t i = 0u; i < n_samples; i++) {
        size_t seg = i / seg_len;
        if (seg >= n_ratios) seg = n_ratios - 1u;
        int resync = ((i & 4095u) == 0u);
        if (seg != cur_seg) {
            cur_seg = seg;
            double freq = f0 * ratios[(seg + seed_off) % n_ratios];
            dw_l = MUSE_TWO_PI * freq * inv_sr;
            dw_r = dw_l * 1.0025;
            dw_15 = dw_l * 1.5;
            dc_l = cos(dw_l); ds_l = sin(dw_l);
            dc_r = cos(dw_r); ds_r = sin(dw_r);
            dc_15 = cos(dw_15); ds_15 = sin(dw_15);
            resync = 1;
        }
        if (resync) {
            double di = (double)i;
            double a_l = dw_l * di;
            double a_r = dw_r * di + 0.18;
            double a_15 = dw_15 * di;
            double a_br = dw_br * di + pseed_d;
            double a_sub = dw_sub * di;
            s_l = sin(a_l); c_l = cos(a_l);
            s_r = sin(a_r); c_r = cos(a_r);
            s_15 = sin(a_15); c_15 = cos(a_15);
            s_br = sin(a_br); c_br = cos(a_br);
            s_sub = sin(a_sub); c_sub = cos(a_sub);
        }
        double env = 1.0;
        if (fade_n > 0u) {
            if (i < fade_n) {
                env = (double)i * inv_fade;
            } else if (i > tail_start) {
                env = (double)(n_samples - i) * inv_fade;
                if (env < 0.0) env = 0.0;
            }
        }
        double breath = 0.84 + 0.16 * s_br;
        double mod = env * breath;
        double s15_l = s_15 * cos_030 + c_15 * sin_030;
        double s15_r = s_15 * cos_065 + c_15 * sin_065;
        double ssub_r = s_sub * cos_012 + c_sub * sin_012;
        double l_sig = (0.48 * s_l + 0.24 * s15_l + 0.14 * s_sub) * mod;
        double r_sig = (0.48 * s_r + 0.24 * s15_r + 0.14 * ssub_r) * mod;
        if (l_sig < -0.92) l_sig = -0.92;
        else if (l_sig > 0.92) l_sig = 0.92;
        if (r_sig < -0.92) r_sig = -0.92;
        else if (r_sig > 0.92) r_sig = 0.92;

        double al = fabs(l_sig);
        double ar = fabs(r_sig);
        double amp = (al > ar) ? al : ar;
        if (amp > peak_val) peak_val = amp;
        sq_sum += 0.5 * (l_sig * l_sig + r_sig * r_sig);
        size_t b_idx = i / bin_size;
        if (b_idx >= 32u) b_idx = 31u;
        if (amp > out_env_bins32[b_idx]) out_env_bins32[b_idx] = amp;

        out_stereo_pcm[i * 2u] = (int16_t)(l_sig * 32767.0);
        out_stereo_pcm[i * 2u + 1u] = (int16_t)(r_sig * 32767.0);

        double t_s;
        t_s = s_l * dc_l + c_l * ds_l; c_l = c_l * dc_l - s_l * ds_l; s_l = t_s;
        t_s = s_r * dc_r + c_r * ds_r; c_r = c_r * dc_r - s_r * ds_r; s_r = t_s;
        t_s = s_15 * dc_15 + c_15 * ds_15; c_15 = c_15 * dc_15 - s_15 * ds_15; s_15 = t_s;
        t_s = s_br * dc_br + c_br * ds_br; c_br = c_br * dc_br - s_br * ds_br; s_br = t_s;
        t_s = s_sub * dc_sub + c_sub * ds_sub; c_sub = c_sub * dc_sub - s_sub * ds_sub; s_sub = t_s;
    }
    double rms = sqrt(sq_sum / (double)n_samples);
    if (rms < 1e-6) rms = 1e-6;
    *out_rms_dbfs = 20.0 * log10(rms);
    *out_peak = peak_val;
    return n_samples;
}

/* Pillar 16d: Fused Single-Pass Oriental Pentatonic × Cyber Soundscape Synth (Phasor + Multiplicative Decay) */
MUSE_API size_t muse_fascon_synth_soundscape_i16(
    size_t n_samples,
    int sample_rate,
    const double *freqs,
    size_t n_freqs,
    int seed_mod5,
    int16_t *out_stereo_pcm
) {
    if (!out_stereo_pcm || !freqs || n_samples == 0u || n_freqs == 0u || sample_rate <= 0) {
        return 0u;
    }
    static const double PENTA[6] = {1.0, 1.125, 1.25, 1.5, 1.6667, 2.0};
    const double inv_sr = 1.0 / (double)sample_rate;
    const double inv_total = 1.0 / (double)n_samples;
    const size_t step_len = (n_samples / 8u > 0u) ? (n_samples / 8u) : 1u;
    const size_t s_off = (size_t)((seed_mod5 % 5 + 5) % 5);
    const double decay_mul = exp(-3.8 * inv_sr);
    const double dw12 = MUSE_TWO_PI * 1.2 * inv_sr;
    const double dw16 = MUSE_TWO_PI * 1.6 * inv_sr;
    const double dc12 = cos(dw12), ds12 = sin(dw12);
    const double dc16 = cos(dw16), ds16 = sin(dw16);

    size_t cur_step = (size_t)-1;
    double dw_pad = 0.0, dw_bl = 0.0, dw_br = 0.0, dw_h = 0.0, dw_sub = 0.0;
    double dc_pad = 1.0, ds_pad = 0.0, dc_bl = 1.0, ds_bl = 0.0, dc_br = 1.0, ds_br = 0.0;
    double dc_h = 1.0, ds_h = 0.0, dc_sub = 1.0, ds_sub = 0.0;
    double s_pad = 0.0, c_pad = 1.0, s_bl = 0.0, c_bl = 1.0, s_br = 0.0, c_br = 1.0;
    double s_h = 0.0, c_h = 1.0, s_sub = 0.0, c_sub = 1.0;
    double s12 = 0.0, c12 = 1.0, s16 = 0.0, c16 = 1.0;
    double pluck = 1.0;

    for (size_t i = 0u; i < n_samples; i++) {
        size_t step = i / step_len;
        int resync = ((i & 4095u) == 0u);
        if (step != cur_step) {
            cur_step = step;
            double root = freqs[step % n_freqs];
            double melody_hz = root * PENTA[(step + s_off) % 6u];
            dw_pad = MUSE_TWO_PI * (root * 0.5) * inv_sr;
            dw_bl = MUSE_TWO_PI * melody_hz * inv_sr;
            dw_br = dw_bl * 1.003;
            dw_h = MUSE_TWO_PI * (root * 1.5) * inv_sr;
            dw_sub = MUSE_TWO_PI * (root * 0.25) * inv_sr;
            dc_pad = cos(dw_pad); ds_pad = sin(dw_pad);
            dc_bl = cos(dw_bl); ds_bl = sin(dw_bl);
            dc_br = cos(dw_br); ds_br = sin(dw_br);
            dc_h = cos(dw_h); ds_h = sin(dw_h);
            dc_sub = cos(dw_sub); ds_sub = sin(dw_sub);
            pluck = 1.0;
            resync = 1;
        }
        if (resync) {
            double di = (double)i;
            s_pad = sin(dw_pad * di); c_pad = cos(dw_pad * di);
            s_bl = sin(dw_bl * di); c_bl = cos(dw_bl * di);
            s_br = sin(dw_br * di + 0.45); c_br = cos(dw_br * di + 0.45);
            s_h = sin(dw_h * di); c_h = cos(dw_h * di);
            s_sub = sin(dw_sub * di); c_sub = cos(dw_sub * di);
            s12 = sin(dw12 * di); c12 = cos(dw12 * di);
            s16 = sin(dw16 * di); c16 = cos(dw16 * di);
        }
        double progress = (double)i * inv_total;
        double env = 1.0;
        if (progress < 0.08) {
            env = progress / 0.08;
        } else if (progress > 0.85) {
            env = (1.0 - progress) / 0.15;
            if (env < 0.0) env = 0.0;
        }
        /* Exact trig identity for sin(a + b) where |b| <= 0.25 (Taylor error < 1e-10) */
        double b = 0.25 * s12;
        double b2 = b * b;
        double sin_b = b * (1.0 - b2 * (1.0 / 6.0 - b2 * (1.0 / 120.0)));
        double cos_b = 1.0 - b2 * (0.5 - b2 * (1.0 / 24.0));
        double harmonic = 0.12 * (s_h * cos_b + c_h * sin_b);
        double pad = 0.24 * s_pad;
        double bell_l = 0.28 * pluck * s_bl;
        double bell_r = 0.28 * pluck * s_br;
        double sub_pulse = 0.16 * s_sub * (0.55 + 0.45 * s16);

        out_stereo_pcm[i * 2u] = fsc_clamp_pcm16_bounds(env * (pad + bell_l + harmonic + sub_pulse), -0.92, 0.92);
        out_stereo_pcm[i * 2u + 1u] = fsc_clamp_pcm16_bounds(env * (pad + bell_r - 0.5 * harmonic + sub_pulse), -0.92, 0.92);

        pluck *= decay_mul;
        double ts;
        ts = s_pad * dc_pad + c_pad * ds_pad; c_pad = c_pad * dc_pad - s_pad * ds_pad; s_pad = ts;
        ts = s_bl * dc_bl + c_bl * ds_bl; c_bl = c_bl * dc_bl - s_bl * ds_bl; s_bl = ts;
        ts = s_br * dc_br + c_br * ds_br; c_br = c_br * dc_br - s_br * ds_br; s_br = ts;
        ts = s_h * dc_h + c_h * ds_h; c_h = c_h * dc_h - s_h * ds_h; s_h = ts;
        ts = s_sub * dc_sub + c_sub * ds_sub; c_sub = c_sub * dc_sub - s_sub * ds_sub; s_sub = ts;
        ts = s12 * dc12 + c12 * ds12; c12 = c12 * dc12 - s12 * ds12; s12 = ts;
        ts = s16 * dc16 + c16 * ds16; c16 = c16 * dc16 - s16 * ds16; s16 = ts;
    }
    return n_samples;
}

/* Pillar 17: Face Keyframe Velocity-Clamp + EMA Stabilizer */
MUSE_API int muse_fascon_stabilize_keyframes_f64(
    const double *times,
    const double *raw_centers,
    size_t n,
    double max_speed,
    double alpha,
    double *out_centers,
    uint64_t *out_clamped_count,
    double *out_max_raw_speed,
    double *out_max_output_speed
) {
    if (!times || !raw_centers || !out_centers || !out_clamped_count ||
        !out_max_raw_speed || !out_max_output_speed || n < 2u ||
        max_speed <= 0.0 || alpha <= 0.0 || alpha > 1.0) {
        return -1;
    }
    out_centers[0] = raw_centers[0];
    fsc_StabilizeState st = {times[0], raw_centers[0], raw_centers[0], 0u, 0.0, 0.0};
    size_t pos = 1u;
    while (pos < n) {
        size_t rem = n - pos;
        size_t take = (rem >= 256u) ? 256u : rem;
        if (take == 256u) {
            fsc_stabilize_keyframe_block_256(times + pos, raw_centers + pos, 256u, max_speed, alpha, &st, out_centers + pos);
        } else {
            double bt[256];
            double br[256];
            double bo[256];
            memset(bt, 0, sizeof(bt));
            memset(br, 0, sizeof(br));
            memcpy(bt, times + pos, take * sizeof(double));
            memcpy(br, raw_centers + pos, take * sizeof(double));
            fsc_stabilize_keyframe_block_256(bt, br, take, max_speed, alpha, &st, bo);
            memcpy(out_centers + pos, bo, take * sizeof(double));
        }
        pos += take;
    }
    *out_clamped_count = st.clamped_cnt;
    *out_max_raw_speed = st.max_raw_spd;
    *out_max_output_speed = st.max_out_spd;
    return 0;
}

/* Pillar 18: Single-Pass RGB Hero Frame Luma + Contrast + 3x3 FIND_EDGES + HSV Saturation */
MUSE_API int muse_fascon_hero_frame_metrics_rgb_u8(
    const uint8_t *rgb_ptr,
    size_t width,
    size_t height,
    double *out_sharpness,
    double *out_luma_mean,
    double *out_contrast,
    double *out_saturation
) {
    if (!rgb_ptr || !out_sharpness || !out_luma_mean || !out_contrast || !out_saturation ||
        width == 0u || height == 0u) {
        return -1;
    }
    const size_t total = width * height;
    fsc_HeroRgbState rgb_st = {0u, 0u, 0u};
    fsc_HeroEdgeState edge_st = {0u, 0u};

    if (width <= 320u) {
        uint8_t row_ring[3][320];
        uint8_t rgb_pad[960];
        for (size_t y = 0u; y < height; y++) {
            uint8_t *dst_gray = row_ring[y % 3u];
            if (width == 320u) {
                fsc_hero_rgb_row_320(rgb_ptr + y * 960u, 320u, dst_gray, &rgb_st);
            } else {
                memset(rgb_pad, 0, sizeof(rgb_pad));
                memcpy(rgb_pad, rgb_ptr + y * width * 3u, width * 3u);
                fsc_hero_rgb_row_320(rgb_pad, width, dst_gray, &rgb_st);
            }
            if (y == 0u) {
                for (size_t x = 0u; x < width; x++) {
                    uint64_t v = dst_gray[x];
                    edge_st.edge_sum += v;
                    edge_st.edge_sum_sq += v * v;
                }
            } else if (y >= 2u) {
                fsc_hero_edges_row_320(
                    row_ring[(y - 2u) % 3u],
                    row_ring[(y - 1u) % 3u],
                    row_ring[y % 3u],
                    width,
                    &edge_st
                );
            }
        }
        if (height > 1u) {
            uint8_t *last_gray = row_ring[(height - 1u) % 3u];
            for (size_t x = 0u; x < width; x++) {
                uint64_t v = last_gray[x];
                edge_st.edge_sum += v;
                edge_st.edge_sum_sq += v * v;
            }
        }
    } else {
        uint8_t *gray_buf = (uint8_t *)malloc(total);
        if (!gray_buf) {
            return -2;
        }
        for (size_t i = 0u; i < total; i++) {
            uint32_t r = rgb_ptr[i * 3u];
            uint32_t g = rgb_ptr[i * 3u + 1u];
            uint32_t b = rgb_ptr[i * 3u + 2u];
            uint32_t luma = (r * 19595u + g * 38470u + b * 7471u + 32768u) >> 16;
            gray_buf[i] = (uint8_t)luma;
            rgb_st.gray_sum += (uint64_t)luma;
            rgb_st.gray_sum_sq += (uint64_t)luma * (uint64_t)luma;
            uint32_t mx = r > g ? r : g;
            if (b > mx) mx = b;
            uint32_t mn = r < g ? r : g;
            if (b < mn) mn = b;
            if (mx > 0u) {
                rgb_st.sat_sum += (uint64_t)((255u * (mx - mn)) / mx);
            }
        }
        for (size_t y = 0u; y < height; y++) {
            const uint8_t *curr = gray_buf + y * width;
            if (y == 0u || y + 1u == height) {
                for (size_t x = 0u; x < width; x++) {
                    uint64_t v = curr[x];
                    edge_st.edge_sum += v;
                    edge_st.edge_sum_sq += v * v;
                }
            } else {
                const uint8_t *prev = curr - width;
                const uint8_t *next = curr + width;
                uint64_t lb = curr[0];
                edge_st.edge_sum += lb;
                edge_st.edge_sum_sq += lb * lb;
                if (width > 1u) {
                    uint64_t rb = curr[width - 1u];
                    edge_st.edge_sum += rb;
                    edge_st.edge_sum_sq += rb * rb;
                }
                for (size_t x = 1u; x + 1u < width; x++) {
                    int ev = 8 * (int)curr[x] - (
                        (int)prev[x - 1u] + (int)prev[x] + (int)prev[x + 1u] +
                        (int)curr[x - 1u] + (int)curr[x + 1u] +
                        (int)next[x - 1u] + (int)next[x] + (int)next[x + 1u]
                    );
                    if (ev < 0) ev = 0;
                    else if (ev > 255) ev = 255;
                    uint64_t ev64 = (uint64_t)ev;
                    edge_st.edge_sum += ev64;
                    edge_st.edge_sum_sq += ev64 * ev64;
                }
            }
        }
        free(gray_buf);
    }

    double inv_n = 1.0 / (double)total;
    double luma_mean = (double)rgb_st.gray_sum * inv_n;
    double luma_var = (double)rgb_st.gray_sum_sq * inv_n - luma_mean * luma_mean;
    if (luma_var < 0.0) luma_var = 0.0;
    double edge_mean = (double)edge_st.edge_sum * inv_n;
    double edge_var = (double)edge_st.edge_sum_sq * inv_n - edge_mean * edge_mean;
    if (edge_var < 0.0) edge_var = 0.0;

    *out_sharpness = sqrt(edge_var);
    *out_luma_mean = luma_mean;
    *out_contrast = sqrt(luma_var);
    *out_saturation = (double)rgb_st.sat_sum * inv_n;
    return 0;
}

/* Pillar 19: Zero-Temp-Buffer Podcast Voice Stem Resample + Stereo Pan */
MUSE_API size_t muse_fascon_resample_pan_i16(
    const int16_t *in_pcm,
    size_t n_frames,
    size_t in_channels,
    double step,
    double pan_l,
    double pan_r,
    int16_t *out_stereo_pcm,
    size_t out_frames_cap
) {
    if (!in_pcm || !out_stereo_pcm || n_frames == 0u || in_channels == 0u ||
        step <= 0.0 || out_frames_cap == 0u) {
        return 0u;
    }
    size_t out_n = (size_t)ceil((double)n_frames / step);
    if (out_n > out_frames_cap) out_n = out_frames_cap;
    int16_t mono_chunk[512];
    int16_t stereo_chunk[1024];
    size_t pos = 0u;
    const size_t max_src = n_frames - 1u;
    while (pos < out_n) {
        size_t rem = out_n - pos;
        size_t take = (rem >= 512u) ? 512u : rem;
        for (size_t k = 0u; k < take; k++) {
            size_t src_idx = (size_t)((double)(pos + k) * step);
            if (src_idx > max_src) src_idx = max_src;
            mono_chunk[k] = in_pcm[src_idx * in_channels];
        }
        if (take == 512u) {
            fsc_resample_pan_clamp_stereo_512(mono_chunk, 512u, pan_l, pan_r, out_stereo_pcm + pos * 2u);
        } else {
            fsc_resample_pan_clamp_stereo_512(mono_chunk, take, pan_l, pan_r, stereo_chunk);
            memcpy(out_stereo_pcm + pos * 2u, stereo_chunk, take * 2u * sizeof(int16_t));
        }
        pos += take;
    }
    return out_n;
}

/* ───── Phase 5 Hyper-Scale & Pixel/Lexical Exports (ABI v10006, Pillars 20-25) ───── */

static float vec_norm_f32_span(const float *row, size_t dim) {
    float sq = 0.0f;
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        sq += fsc_vec_norm_sq_256(row + pos);
        pos += 256u;
    }
    if (pos < dim) {
        float tail[256];
        size_t rem = dim - pos;
        memset(tail, 0, sizeof(tail));
        memcpy(tail, row + pos, rem * sizeof(float));
        sq += fsc_vec_norm_sq_tail(tail, rem);
    }
    return (sq > 0.0f) ? sqrtf(sq) : 0.0f;
}

static float vec_dot_f32_span(const float *a, const float *b, size_t dim) {
    float d = 0.0f;
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        d += fsc_vec_dot_only_256(a + pos, b + pos);
        pos += 256u;
    }
    if (pos < dim) {
        float ta[256];
        float tb[256];
        size_t rem = dim - pos;
        memset(ta, 0, sizeof(ta));
        memset(tb, 0, sizeof(tb));
        memcpy(ta, a + pos, rem * sizeof(float));
        memcpy(tb, b + pos, rem * sizeof(float));
        d += fsc_vec_dot_only_tail(ta, tb, rem);
    }
    return d;
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
static int muse_cpu_has_avx2(void) {
    static int cached = -1;
    int v = cached;
    if (v >= 0) return v;
    uint32_t eax = 0u, ebx = 0u, ecx = 0u, edx = 0u;
    __asm__ __volatile__("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx) : "a"(0u));
    if (eax < 7u) { cached = 0; return 0; }
    __asm__ __volatile__("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx) : "a"(1u), "c"(0u));
    if ((ecx & 0x18000000u) != 0x18000000u) { cached = 0; return 0; }
    uint32_t xcr0_lo = 0u, xcr0_hi = 0u;
    __asm__ __volatile__("xgetbv" : "=a"(xcr0_lo), "=d"(xcr0_hi) : "c"(0u));
    if ((xcr0_lo & 0x6u) != 0x6u) { cached = 0; return 0; }
    __asm__ __volatile__("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx) : "a"(7u), "c"(0u));
    v = ((ebx & (1u << 5u)) != 0u) ? 1 : 0;
    cached = v;
    return v;
}
#elif defined(__aarch64__) && (defined(__GNUC__) || defined(__clang__))
#include <arm_neon.h>
#endif

static inline int8_t quantize_unit_scalar_i8(float scaled) {
    int q = (int)(scaled >= 0.0f ? (scaled + 0.5f) : (scaled - 0.5f));
    if (q > 127) q = 127;
    else if (q < -127) q = -127;
    return (int8_t)q;
}

static inline int32_t dot_i8_fast(const int8_t * restrict a, const int8_t * restrict b, size_t dim) {
#if defined(__aarch64__) && (defined(__GNUC__) || defined(__clang__))
    int32x4_t acc0 = vdupq_n_s32(0);
    int32x4_t acc1 = vdupq_n_s32(0);
    size_t d = 0u;
    for (; d + 16u <= dim; d += 16u) {
        int8x16_t va = vld1q_s8(a + d);
        int8x16_t vb = vld1q_s8(b + d);
        int16x8_t prod_lo = vmull_s8(vget_low_s8(va), vget_low_s8(vb));
        int16x8_t prod_hi = vmull_high_s8(va, vb);
        acc0 = vpadalq_s16(acc0, prod_lo);
        acc1 = vpadalq_s16(acc1, prod_hi);
    }
    int32_t total = vaddvq_s32(vaddq_s32(acc0, acc1));
    for (; d < dim; d++) {
        total += (int32_t)a[d] * (int32_t)b[d];
    }
    return total;
#else
    int32_t s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    size_t d = 0u;
    for (; d + 16u <= dim; d += 16u) {
        s0 += (int32_t)a[d + 0u] * (int32_t)b[d + 0u] + (int32_t)a[d + 1u] * (int32_t)b[d + 1u]
            + (int32_t)a[d + 2u] * (int32_t)b[d + 2u] + (int32_t)a[d + 3u] * (int32_t)b[d + 3u];
        s1 += (int32_t)a[d + 4u] * (int32_t)b[d + 4u] + (int32_t)a[d + 5u] * (int32_t)b[d + 5u]
            + (int32_t)a[d + 6u] * (int32_t)b[d + 6u] + (int32_t)a[d + 7u] * (int32_t)b[d + 7u];
        s2 += (int32_t)a[d + 8u] * (int32_t)b[d + 8u] + (int32_t)a[d + 9u] * (int32_t)b[d + 9u]
            + (int32_t)a[d + 10u] * (int32_t)b[d + 10u] + (int32_t)a[d + 11u] * (int32_t)b[d + 11u];
        s3 += (int32_t)a[d + 12u] * (int32_t)b[d + 12u] + (int32_t)a[d + 13u] * (int32_t)b[d + 13u]
            + (int32_t)a[d + 14u] * (int32_t)b[d + 14u] + (int32_t)a[d + 15u] * (int32_t)b[d + 15u];
    }
    int32_t total = (s0 + s1) + (s2 + s3);
    for (; d < dim; d++) {
        total += (int32_t)a[d] * (int32_t)b[d];
    }
    return total;
#endif
}

/* Pillar 20a: Batch L2-Normalized Symmetric int8 Vector Quantizer */
MUSE_API size_t muse_fascon_quantize_rows_i8(
    const float *matrix_f32,
    size_t n_rows,
    size_t dim,
    int8_t *out_q_i8,
    float *out_norms_f32
) {
    if (!matrix_f32 || !out_q_i8 || !out_norms_f32 || n_rows == 0u || dim == 0u) {
        return 0u;
    }
    for (size_t r = 0u; r < n_rows; r++) {
        const float *src = matrix_f32 + r * dim;
        int8_t *dst = out_q_i8 + r * dim;
        float norm = vec_norm_f32_span(src, dim);
        out_norms_f32[r] = norm;
        if (norm > 1e-12f) {
            float scale = 127.0f / norm;
            for (size_t d = 0u; d < dim; d++) {
                dst[d] = quantize_unit_scalar_i8(src[d] * scale);
            }
        } else {
            memset(dst, 0, dim * sizeof(int8_t));
        }
    }
    return n_rows;
}

static inline void minheap_i32_sift_down(int32_t *sc, uint32_t *rows, size_t len, size_t idx) {
    while (1) {
        size_t l = idx * 2u + 1u;
        if (l >= len) break;
        size_t r = l + 1u;
        size_t sm = l;
        if (r < len && (sc[r] < sc[l] || (sc[r] == sc[l] && rows[r] > rows[l]))) {
            sm = r;
        }
        if (sc[sm] < sc[idx] || (sc[sm] == sc[idx] && rows[sm] > rows[idx])) {
            int32_t ts = sc[idx]; sc[idx] = sc[sm]; sc[sm] = ts;
            uint32_t tr = rows[idx]; rows[idx] = rows[sm]; rows[sm] = tr;
            idx = sm;
        } else {
            break;
        }
    }
}

static inline void minheap_i32_push_up(int32_t *sc, uint32_t *rows, size_t idx) {
    while (idx > 0u) {
        size_t p = (idx - 1u) >> 1u;
        if (sc[idx] < sc[p] || (sc[idx] == sc[p] && rows[idx] > rows[p])) {
            int32_t ts = sc[p]; sc[p] = sc[idx]; sc[idx] = ts;
            uint32_t tr = rows[p]; rows[p] = rows[idx]; rows[idx] = tr;
            idx = p;
        } else {
            break;
        }
    }
}

static inline void minheap_i32_consider(
    int32_t approx,
    uint32_t r,
    size_t cap_m,
    int32_t * restrict heap_sc,
    uint32_t * restrict heap_rows,
    size_t * restrict io_heap_len
) {
    size_t hlen = *io_heap_len;
    if (hlen < cap_m) {
        heap_sc[hlen] = approx;
        heap_rows[hlen] = r;
        minheap_i32_push_up(heap_sc, heap_rows, hlen);
        *io_heap_len = hlen + 1u;
    } else if (approx > heap_sc[0] || (approx == heap_sc[0] && r < heap_rows[0])) {
        heap_sc[0] = approx;
        heap_rows[0] = r;
        minheap_i32_sift_down(heap_sc, heap_rows, cap_m, 0u);
    }
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx2")))
static inline int32_t dot_i8_row_avx2(const int16_t * restrict q_i16, const int8_t * restrict row_i8, size_t dim) {
    __m256i acc = _mm256_setzero_si256();
    size_t d = 0u;
    for (; d + 16u <= dim; d += 16u) {
        __m256i qv = _mm256_loadu_si256((const __m256i *)(q_i16 + d));
        __m256i rv = _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(row_i8 + d)));
        acc = _mm256_add_epi32(acc, _mm256_madd_epi16(qv, rv));
    }
    __m128i lo = _mm256_castsi256_si128(acc);
    __m128i hi = _mm256_extracti128_si256(acc, 1);
    __m128i s4 = _mm_add_epi32(lo, hi);
    s4 = _mm_hadd_epi32(s4, s4);
    s4 = _mm_hadd_epi32(s4, s4);
    int32_t total = _mm_cvtsi128_si32(s4);
    for (; d < dim; d++) {
        total += (int32_t)q_i16[d] * (int32_t)row_i8[d];
    }
    return total;
}

__attribute__((target("avx2")))
static void scan_i8_span_avx2(
    const int16_t * restrict q_i16,
    const int8_t * restrict mat_base,
    size_t dim,
    size_t row_start,
    size_t row_end,
    size_t cap_m,
    int32_t * restrict heap_sc,
    uint32_t * restrict heap_rows,
    size_t * restrict io_heap_len
) {
    const size_t dim16 = dim & ~(size_t)15u;
    const int has_tail = (dim16 != dim);
    size_t r = row_start;

    for (; r + 4u <= row_end; r += 4u) {
        const int8_t *p0 = mat_base + r * dim;
        const int8_t *p1 = p0 + dim;
        const int8_t *p2 = p1 + dim;
        const int8_t *p3 = p2 + dim;
        __m256i acc0 = _mm256_setzero_si256();
        __m256i acc1 = _mm256_setzero_si256();
        __m256i acc2 = _mm256_setzero_si256();
        __m256i acc3 = _mm256_setzero_si256();

        for (size_t d = 0u; d < dim16; d += 16u) {
            __m256i qv = _mm256_loadu_si256((const __m256i *)(q_i16 + d));
            acc0 = _mm256_add_epi32(acc0, _mm256_madd_epi16(qv, _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(p0 + d)))));
            acc1 = _mm256_add_epi32(acc1, _mm256_madd_epi16(qv, _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(p1 + d)))));
            acc2 = _mm256_add_epi32(acc2, _mm256_madd_epi16(qv, _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(p2 + d)))));
            acc3 = _mm256_add_epi32(acc3, _mm256_madd_epi16(qv, _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(p3 + d)))));
        }

        __m256i h01 = _mm256_hadd_epi32(acc0, acc1);
        __m256i h23 = _mm256_hadd_epi32(acc2, acc3);
        __m256i h0123 = _mm256_hadd_epi32(h01, h23);
        __m128i sums4 = _mm_add_epi32(_mm256_castsi256_si128(h0123), _mm256_extracti128_si256(h0123, 1));

        if (!has_tail && *io_heap_len >= cap_m && heap_sc[0] > INT32_MIN + 1) {
            __m128i vthresh = _mm_set1_epi32(heap_sc[0] - 1);
            if (_mm_movemask_epi8(_mm_cmpgt_epi32(sums4, vthresh)) == 0) {
                continue;
            }
        }

        int32_t s_arr[4];
        _mm_storeu_si128((__m128i *)s_arr, sums4);
        if (has_tail) {
            for (size_t d = dim16; d < dim; d++) {
                int32_t qd = (int32_t)q_i16[d];
                s_arr[0] += qd * (int32_t)p0[d];
                s_arr[1] += qd * (int32_t)p1[d];
                s_arr[2] += qd * (int32_t)p2[d];
                s_arr[3] += qd * (int32_t)p3[d];
            }
        }
        minheap_i32_consider(s_arr[0], (uint32_t)(r + 0u), cap_m, heap_sc, heap_rows, io_heap_len);
        minheap_i32_consider(s_arr[1], (uint32_t)(r + 1u), cap_m, heap_sc, heap_rows, io_heap_len);
        minheap_i32_consider(s_arr[2], (uint32_t)(r + 2u), cap_m, heap_sc, heap_rows, io_heap_len);
        minheap_i32_consider(s_arr[3], (uint32_t)(r + 3u), cap_m, heap_sc, heap_rows, io_heap_len);
    }

    for (; r < row_end; r++) {
        int32_t approx = dot_i8_row_avx2(q_i16, mat_base + r * dim, dim);
        minheap_i32_consider(approx, (uint32_t)r, cap_m, heap_sc, heap_rows, io_heap_len);
    }
}
#endif

static void scan_i8_span_dispatch(
    const int8_t * restrict q_i8,
    const int16_t * restrict q_i16,
    const int8_t * restrict mat_base,
    size_t dim,
    size_t row_start,
    size_t row_end,
    size_t cap_m,
    int32_t * restrict heap_sc,
    uint32_t * restrict heap_rows,
    size_t * restrict io_heap_len,
    int use_avx2
) {
    if (row_end <= row_start) return;
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    if (use_avx2) {
        scan_i8_span_avx2(q_i16, mat_base, dim, row_start, row_end, cap_m, heap_sc, heap_rows, io_heap_len);
        return;
    }
#else
    (void)q_i16;
    (void)use_avx2;
#endif
    for (size_t r = row_start; r < row_end; r++) {
        int32_t approx = dot_i8_fast(q_i8, mat_base + r * dim, dim);
        minheap_i32_consider(approx, (uint32_t)r, cap_m, heap_sc, heap_rows, io_heap_len);
    }
}

static size_t rerank_heap_exact_f32_arena(
    const float *query_f32,
    float q_norm,
    const float *matrix_f32,
    const float *row_norms_f32,
    size_t dim,
    uint32_t *heap_rows,
    size_t heap_len,
    size_t lim_k,
    uint32_t *out_indices,
    float *out_scores
) {
    if (heap_len == 0u) {
        return 0u;
    }
    float exact_scores[256];
    for (size_t i = 0u; i < heap_len; i++) {
        size_t r = (size_t)heap_rows[i];
        float rn = row_norms_f32[r];
        double denom = (double)q_norm * (double)rn;
        if (denom > 1e-12) {
            float dot = vec_dot_f32_span(query_f32, matrix_f32 + r * dim, dim);
            exact_scores[i] = (float)((double)dot / denom);
        } else {
            exact_scores[i] = 0.0f;
        }
    }
    for (size_t i = heap_len; i < 256u; i++) {
        heap_rows[i] = 0u;
        exact_scores[i] = 0.0f;
    }
    uint32_t arena_idx[256];
    float arena_sc[256];
    size_t got = fsc_vec_rerank_arena_topk(heap_rows, exact_scores, heap_len, lim_k, arena_idx, arena_sc);
    if (got > 0u) {
        memcpy(out_indices, arena_idx, got * sizeof(uint32_t));
        memcpy(out_scores, arena_sc, got * sizeof(float));
    }
    return got;
}

/* Pillar 20b: Two-Stage IVF / int8 Pre-Filter + `bump_arena @vec_rerank_scratch` Exact f32 Top-K */
MUSE_API size_t muse_fascon_ivf_int8_topk_f32(
    const float *query_f32,
    const int8_t *q_matrix_i8,
    const float *matrix_f32,
    const float *row_norms_f32,
    size_t n_rows,
    size_t dim,
    const uint32_t *candidate_rows,
    size_t n_candidates,
    size_t rerank_m,
    size_t top_k,
    uint32_t *out_indices,
    float *out_scores
) {
    if (!query_f32 || !q_matrix_i8 || !matrix_f32 || !row_norms_f32 ||
        !out_indices || !out_scores || n_rows == 0u || dim == 0u || top_k == 0u) {
        return 0u;
    }
    const int use_ivf = (candidate_rows != NULL);
    const size_t scan_total = use_ivf ? n_candidates : n_rows;
    if (scan_total == 0u) {
        return 0u;
    }

    float q_norm = vec_norm_f32_span(query_f32, dim);
    if (q_norm <= 1e-12f) {
        return 0u;
    }

    int8_t q_stack[512];
    int16_t q16_stack[512];
    int8_t *q_i8 = (dim <= 512u) ? q_stack : (int8_t *)malloc(dim * sizeof(int8_t));
    int16_t *q_i16 = (dim <= 512u) ? q16_stack : (int16_t *)malloc(dim * sizeof(int16_t));
    if (!q_i8 || !q_i16) {
        if (q_i8 != q_stack) free(q_i8);
        if (q_i16 != q16_stack) free(q_i16);
        return 0u;
    }
    const float q_scale = 127.0f / q_norm;
    for (size_t d = 0u; d < dim; d++) {
        int8_t qi = quantize_unit_scalar_i8(query_f32[d] * q_scale);
        q_i8[d] = qi;
        q_i16[d] = (int16_t)qi;
    }

    size_t lim_k = (top_k > 256u) ? 256u : top_k;
    if (lim_k > scan_total) lim_k = scan_total;
    size_t cap_m = rerank_m;
    if (cap_m < lim_k) cap_m = lim_k;
    if (cap_m > 256u) cap_m = 256u;
    if (cap_m > scan_total) cap_m = scan_total;

    int32_t heap_sc[256];
    uint32_t heap_rows[256];
    size_t heap_len = 0u;
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    const int use_avx2 = muse_cpu_has_avx2();
#else
    const int use_avx2 = 0;
#endif

    if (use_ivf) {
        for (size_t ci = 0u; ci < scan_total; ci++) {
            uint32_t r = candidate_rows[ci];
            if ((size_t)r >= n_rows) continue;
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
            int32_t approx = use_avx2
                ? dot_i8_row_avx2(q_i16, q_matrix_i8 + (size_t)r * dim, dim)
                : dot_i8_fast(q_i8, q_matrix_i8 + (size_t)r * dim, dim);
#else
            int32_t approx = dot_i8_fast(q_i8, q_matrix_i8 + (size_t)r * dim, dim);
#endif
            minheap_i32_consider(approx, r, cap_m, heap_sc, heap_rows, &heap_len);
        }
    } else {
        scan_i8_span_dispatch(q_i8, q_i16, q_matrix_i8, dim, 0u, n_rows, cap_m, heap_sc, heap_rows, &heap_len, use_avx2);
    }

    if (q_i8 != q_stack) free(q_i8);
    if (q_i16 != q16_stack) free(q_i16);
    return rerank_heap_exact_f32_arena(
        query_f32, q_norm, matrix_f32, row_norms_f32, dim,
        heap_rows, heap_len, lim_k, out_indices, out_scores
    );
}

/* Pillar 20c: Fused Contiguous IVF Bucket Centroid Prober + 4-Row SIMD int8 Scanner + `bump_arena` Exact f32 Top-K */
MUSE_API size_t muse_fascon_ivf_buckets_topk_f32(
    const float *query_f32,
    const int8_t *q_matrix_i8,
    const float *matrix_f32,
    const float *row_norms_f32,
    size_t n_rows,
    size_t dim,
    const float *centroids_f32,
    const uint32_t *bucket_offsets,
    size_t n_buckets,
    size_t n_probes,
    size_t rerank_m,
    size_t top_k,
    uint32_t *out_indices,
    float *out_scores
) {
    if (!query_f32 || !q_matrix_i8 || !matrix_f32 || !row_norms_f32 ||
        !centroids_f32 || !bucket_offsets || !out_indices || !out_scores ||
        n_rows == 0u || dim == 0u || n_buckets == 0u || n_buckets > 512u || top_k == 0u) {
        return 0u;
    }
    if (n_probes == 0u || n_probes >= n_buckets) {
        return muse_fascon_ivf_int8_topk_f32(
            query_f32, q_matrix_i8, matrix_f32, row_norms_f32,
            n_rows, dim, NULL, 0u, rerank_m, top_k, out_indices, out_scores
        );
    }

    float q_norm = vec_norm_f32_span(query_f32, dim);
    if (q_norm <= 1e-12f) {
        return 0u;
    }

    /* 1. Score all `n_buckets` unit centroids in L1 cache and select top `n_probes` buckets */
    float c_scores[512];
    uint8_t c_picked[512];
    for (size_t b = 0u; b < n_buckets; b++) {
        c_scores[b] = vec_dot_f32_span(query_f32, centroids_f32 + b * dim, dim);
        c_picked[b] = 0u;
    }

    uint32_t probed_buckets[512];
    size_t total_probed_rows = 0u;
    size_t actual_probes = 0u;
    for (size_t p = 0u; p < n_probes; p++) {
        size_t best_b = n_buckets;
        float best_sc = -1e30f;
        for (size_t b = 0u; b < n_buckets; b++) {
            if (!c_picked[b] && c_scores[b] > best_sc) {
                best_sc = c_scores[b];
                best_b = b;
            }
        }
        if (best_b >= n_buckets) break;
        c_picked[best_b] = 1u;
        uint32_t bs = bucket_offsets[best_b];
        uint32_t be = bucket_offsets[best_b + 1u];
        if (be > bs && (size_t)be <= n_rows) {
            probed_buckets[actual_probes++] = (uint32_t)best_b;
            total_probed_rows += (size_t)(be - bs);
        }
    }
    if (total_probed_rows == 0u) {
        return 0u;
    }

    /* 2. Pre-expand quantized query once and stream each bucket's contiguous rows sequentially */
    int8_t q_stack[512];
    int16_t q16_stack[512];
    int8_t *q_i8 = (dim <= 512u) ? q_stack : (int8_t *)malloc(dim * sizeof(int8_t));
    int16_t *q_i16 = (dim <= 512u) ? q16_stack : (int16_t *)malloc(dim * sizeof(int16_t));
    if (!q_i8 || !q_i16) {
        if (q_i8 != q_stack) free(q_i8);
        if (q_i16 != q16_stack) free(q_i16);
        return 0u;
    }
    const float q_scale = 127.0f / q_norm;
    for (size_t d = 0u; d < dim; d++) {
        int8_t qi = quantize_unit_scalar_i8(query_f32[d] * q_scale);
        q_i8[d] = qi;
        q_i16[d] = (int16_t)qi;
    }

    size_t lim_k = (top_k > 256u) ? 256u : top_k;
    if (lim_k > total_probed_rows) lim_k = total_probed_rows;
    size_t cap_m = rerank_m;
    if (cap_m < lim_k) cap_m = lim_k;
    if (cap_m > 256u) cap_m = 256u;
    if (cap_m > total_probed_rows) cap_m = total_probed_rows;

    int32_t heap_sc[256];
    uint32_t heap_rows[256];
    size_t heap_len = 0u;
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    const int use_avx2 = muse_cpu_has_avx2();
#else
    const int use_avx2 = 0;
#endif

    for (size_t p = 0u; p < actual_probes; p++) {
        uint32_t b = probed_buckets[p];
        size_t bs = (size_t)bucket_offsets[b];
        size_t be = (size_t)bucket_offsets[b + 1u];
        scan_i8_span_dispatch(q_i8, q_i16, q_matrix_i8, dim, bs, be, cap_m, heap_sc, heap_rows, &heap_len, use_avx2);
    }

    if (q_i8 != q_stack) free(q_i8);
    if (q_i16 != q16_stack) free(q_i16);

    /* 3. Exact `f32` cosine rerank inside `bump_arena @vec_rerank_scratch` */
    return rerank_heap_exact_f32_arena(
        query_f32, q_norm, matrix_f32, row_norms_f32, dim,
        heap_rows, heap_len, lim_k, out_indices, out_scores
    );
}

/* Pillar 21 & 27: AVX2 Channelized Single-Pass RGB24/RGBX32 Visual Signature Engine */
static void init_sat_recip_q16(uint32_t recip_q16[256]) {
    recip_q16[0] = 0u;
    for (uint32_t m = 1u; m < 256u; m++) {
        recip_q16[m] = ((255u << 16u) + m - 1u) / m;
    }
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx2")))
static inline uint64_t hsum256_epu32_u64(__m256i v) {
    uint32_t lanes[8];
    _mm256_storeu_si256((__m256i *)lanes, v);
    return (uint64_t)lanes[0] + (uint64_t)lanes[1] + (uint64_t)lanes[2] + (uint64_t)lanes[3]
         + (uint64_t)lanes[4] + (uint64_t)lanes[5] + (uint64_t)lanes[6] + (uint64_t)lanes[7];
}

__attribute__((target("avx2")))
static size_t rgb_sig_avx2_channelized(
    const uint8_t * restrict rgb_ptr,
    size_t n_pixels,
    size_t pixel_stride,
    const uint32_t recip_q16[256],
    uint32_t h0[48],
    uint32_t h1[48],
    uint32_t h2[48],
    uint32_t h3[48],
    fsc_RgbChannelAccumState * restrict st
) {
    const __m128i zero128 = _mm_setzero_si128();
    const __m128i mask_0f = _mm_set1_epi8(0x0F);
    const __m256i ones16 = _mm256_set1_epi16(1);
    const __m256i two16 = _mm256_set1_epi16(2);
    const __m256i coeff_rg = _mm256_setr_epi16(
        19595, 19235, 19595, 19235, 19595, 19235, 19595, 19235,
        19595, 19235, 19595, 19235, 19595, 19235, 19595, 19235
    );
    const __m256i coeff_bc = _mm256_setr_epi16(
        7471, 16384, 7471, 16384, 7471, 16384, 7471, 16384,
        7471, 16384, 7471, 16384, 7471, 16384, 7471, 16384
    );

    /* RGB24 (48 bytes -> 16 planar pixels) SSSE3/AVX2 shuffle masks */
    const __m128i sh_r0 = _mm_setr_epi8( 0,  3,  6,  9, 12, 15, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1);
    const __m128i sh_r1 = _mm_setr_epi8(-1, -1, -1, -1, -1, -1,  2,  5,  8, 11, 14, -1, -1, -1, -1, -1);
    const __m128i sh_r2 = _mm_setr_epi8(-1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,  1,  4,  7, 10, 13);

    const __m128i sh_g0 = _mm_setr_epi8( 1,  4,  7, 10, 13, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1);
    const __m128i sh_g1 = _mm_setr_epi8(-1, -1, -1, -1, -1,  0,  3,  6,  9, 12, 15, -1, -1, -1, -1, -1);
    const __m128i sh_g2 = _mm_setr_epi8(-1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,  2,  5,  8, 11, 14);

    const __m128i sh_b0 = _mm_setr_epi8( 2,  5,  8, 11, 14, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1);
    const __m128i sh_b1 = _mm_setr_epi8(-1, -1, -1, -1, -1,  1,  4,  7, 10, 13, -1, -1, -1, -1, -1, -1);
    const __m128i sh_b2 = _mm_setr_epi8(-1, -1, -1, -1, -1, -1, -1, -1, -1, -1,  0,  3,  6,  9, 12, 15);

    /* RGBX32 (64 bytes -> 16 planar pixels) AVX2 shuffle masks */
    const __m256i sh4_r_lo = _mm256_setr_epi8(
         0,  4,  8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
         0,  4,  8, 12, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1
    );
    const __m256i sh4_r_hi = _mm256_setr_epi8(
        -1, -1, -1, -1,  0,  4,  8, 12, -1, -1, -1, -1, -1, -1, -1, -1,
        -1, -1, -1, -1,  0,  4,  8, 12, -1, -1, -1, -1, -1, -1, -1, -1
    );
    const __m256i sh4_g_lo = _mm256_setr_epi8(
         1,  5,  9, 13, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
         1,  5,  9, 13, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1
    );
    const __m256i sh4_g_hi = _mm256_setr_epi8(
        -1, -1, -1, -1,  1,  5,  9, 13, -1, -1, -1, -1, -1, -1, -1, -1,
        -1, -1, -1, -1,  1,  5,  9, 13, -1, -1, -1, -1, -1, -1, -1, -1
    );
    const __m256i sh4_b_lo = _mm256_setr_epi8(
         2,  6, 10, 14, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
         2,  6, 10, 14, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1
    );
    const __m256i sh4_b_hi = _mm256_setr_epi8(
        -1, -1, -1, -1,  2,  6, 10, 14, -1, -1, -1, -1, -1, -1, -1, -1,
        -1, -1, -1, -1,  2,  6, 10, 14, -1, -1, -1, -1, -1, -1, -1, -1
    );

    __m128i sr_v64 = _mm_setzero_si128();
    __m128i sg_v64 = _mm_setzero_si128();
    __m128i sb_v64 = _mm_setzero_si128();
    __m256i sqr_v32 = _mm256_setzero_si256();
    __m256i sqg_v32 = _mm256_setzero_si256();
    __m256i sqb_v32 = _mm256_setzero_si256();
    __m256i sluma_v32 = _mm256_setzero_si256();
    __m256i sqluma_v32 = _mm256_setzero_si256();
    __m256i ssat_v32 = _mm256_setzero_si256();

    uint8_t rb[16], gb[16], bb[16];
    size_t i = 0u;
    size_t blocks_since_flush = 0u;

    for (; i + 16u <= n_pixels; i += 16u) {
        const uint8_t *p = rgb_ptr + i * pixel_stride;
        __m128i r8, g8, b8;
        if (pixel_stride == 4u) {
            __m256i w0 = _mm256_loadu_si256((const __m256i *)(p));
            __m256i w1 = _mm256_loadu_si256((const __m256i *)(p + 32u));
            __m256i rw = _mm256_or_si256(_mm256_shuffle_epi8(w0, sh4_r_lo), _mm256_shuffle_epi8(w1, sh4_r_hi));
            __m256i gw = _mm256_or_si256(_mm256_shuffle_epi8(w0, sh4_g_lo), _mm256_shuffle_epi8(w1, sh4_g_hi));
            __m256i bw = _mm256_or_si256(_mm256_shuffle_epi8(w0, sh4_b_lo), _mm256_shuffle_epi8(w1, sh4_b_hi));
            r8 = _mm_unpacklo_epi64(_mm256_castsi256_si128(rw), _mm256_extracti128_si256(rw, 1));
            g8 = _mm_unpacklo_epi64(_mm256_castsi256_si128(gw), _mm256_extracti128_si256(gw, 1));
            b8 = _mm_unpacklo_epi64(_mm256_castsi256_si128(bw), _mm256_extracti128_si256(bw, 1));
        } else {
            __m128i c0 = _mm_loadu_si128((const __m128i *)(p));
            __m128i c1 = _mm_loadu_si128((const __m128i *)(p + 16u));
            __m128i c2 = _mm_loadu_si128((const __m128i *)(p + 32u));
            r8 = _mm_or_si128(_mm_or_si128(_mm_shuffle_epi8(c0, sh_r0), _mm_shuffle_epi8(c1, sh_r1)), _mm_shuffle_epi8(c2, sh_r2));
            g8 = _mm_or_si128(_mm_or_si128(_mm_shuffle_epi8(c0, sh_g0), _mm_shuffle_epi8(c1, sh_g1)), _mm_shuffle_epi8(c2, sh_g2));
            b8 = _mm_or_si128(_mm_or_si128(_mm_shuffle_epi8(c0, sh_b0), _mm_shuffle_epi8(c1, sh_b1)), _mm_shuffle_epi8(c2, sh_b2));
        }

        /* 1. Planar 16-lane RGB sums & sum-of-squares */
        sr_v64 = _mm_add_epi64(sr_v64, _mm_sad_epu8(r8, zero128));
        sg_v64 = _mm_add_epi64(sg_v64, _mm_sad_epu8(g8, zero128));
        sb_v64 = _mm_add_epi64(sb_v64, _mm_sad_epu8(b8, zero128));

        __m256i r16 = _mm256_cvtepu8_epi16(r8);
        __m256i g16 = _mm256_cvtepu8_epi16(g8);
        __m256i b16 = _mm256_cvtepu8_epi16(b8);
        sqr_v32 = _mm256_add_epi32(sqr_v32, _mm256_madd_epi16(r16, r16));
        sqg_v32 = _mm256_add_epi32(sqg_v32, _mm256_madd_epi16(g16, g16));
        sqb_v32 = _mm256_add_epi32(sqb_v32, _mm256_madd_epi16(b16, b16));

        /* 2. Exact BT.601 fixed-point luma ((19595*R + 38470*G + 7471*B + 32768) >> 16) */
        __m256i g2_16 = _mm256_add_epi16(g16, g16);
        __m256i rg_lo = _mm256_unpacklo_epi16(r16, g2_16);
        __m256i rg_hi = _mm256_unpackhi_epi16(r16, g2_16);
        __m256i bc_lo = _mm256_unpacklo_epi16(b16, two16);
        __m256i bc_hi = _mm256_unpackhi_epi16(b16, two16);
        __m256i luma_lo32 = _mm256_srli_epi32(_mm256_add_epi32(_mm256_madd_epi16(rg_lo, coeff_rg), _mm256_madd_epi16(bc_lo, coeff_bc)), 16);
        __m256i luma_hi32 = _mm256_srli_epi32(_mm256_add_epi32(_mm256_madd_epi16(rg_hi, coeff_rg), _mm256_madd_epi16(bc_hi, coeff_bc)), 16);
        __m256i luma16 = _mm256_packus_epi32(luma_lo32, luma_hi32);
        sluma_v32 = _mm256_add_epi32(sluma_v32, _mm256_madd_epi16(luma16, ones16));
        sqluma_v32 = _mm256_add_epi32(sqluma_v32, _mm256_madd_epi16(luma16, luma16));

        /* 3. Exact division-free HSV saturation ((255 * (mx - mn)) / mx) via Q16 reciprocal gather */
        __m128i mx8 = _mm_max_epu8(_mm_max_epu8(r8, g8), b8);
        __m128i mn8 = _mm_min_epu8(_mm_min_epu8(r8, g8), b8);
        __m128i diff8 = _mm_sub_epi8(mx8, mn8);
        if (!_mm_testz_si128(diff8, diff8)) {
            __m256i mx_lo32 = _mm256_cvtepu8_epi32(mx8);
            __m256i df_lo32 = _mm256_cvtepu8_epi32(diff8);
            __m256i rc_lo32 = _mm256_i32gather_epi32((const int *)recip_q16, mx_lo32, 4);
            __m256i sat_lo32 = _mm256_srli_epi32(_mm256_mullo_epi32(df_lo32, rc_lo32), 16);

            __m128i mx_hi8 = _mm_srli_si128(mx8, 8);
            __m128i df_hi8 = _mm_srli_si128(diff8, 8);
            __m256i mx_hi32 = _mm256_cvtepu8_epi32(mx_hi8);
            __m256i df_hi32 = _mm256_cvtepu8_epi32(df_hi8);
            __m256i rc_hi32 = _mm256_i32gather_epi32((const int *)recip_q16, mx_hi32, 4);
            __m256i sat_hi32 = _mm256_srli_epi32(_mm256_mullo_epi32(df_hi32, rc_hi32), 16);

            ssat_v32 = _mm256_add_epi32(ssat_v32, _mm256_add_epi32(sat_lo32, sat_hi32));
        }

        /* 4. 4-way interleaved 48-bin histogram (breaks store-to-load forwarding stalls on solid runs) */
        _mm_storeu_si128((__m128i *)rb, _mm_and_si128(_mm_srli_epi16(r8, 4), mask_0f));
        _mm_storeu_si128((__m128i *)gb, _mm_and_si128(_mm_srli_epi16(g8, 4), mask_0f));
        _mm_storeu_si128((__m128i *)bb, _mm_and_si128(_mm_srli_epi16(b8, 4), mask_0f));
        for (size_t k = 0u; k < 16u; k += 4u) {
            h0[rb[k + 0u]]++; h1[rb[k + 1u]]++; h2[rb[k + 2u]]++; h3[rb[k + 3u]]++;
            h0[16u + gb[k + 0u]]++; h1[16u + gb[k + 1u]]++; h2[16u + gb[k + 2u]]++; h3[16u + gb[k + 3u]]++;
            h0[32u + bb[k + 0u]]++; h1[32u + bb[k + 1u]]++; h2[32u + bb[k + 2u]]++; h3[32u + bb[k + 3u]]++;
        }

        blocks_since_flush++;
        if (blocks_since_flush >= 4096u) {
            st->sqr += hsum256_epu32_u64(sqr_v32); sqr_v32 = _mm256_setzero_si256();
            st->sqg += hsum256_epu32_u64(sqg_v32); sqg_v32 = _mm256_setzero_si256();
            st->sqb += hsum256_epu32_u64(sqb_v32); sqb_v32 = _mm256_setzero_si256();
            st->sluma += hsum256_epu32_u64(sluma_v32); sluma_v32 = _mm256_setzero_si256();
            st->sqluma += hsum256_epu32_u64(sqluma_v32); sqluma_v32 = _mm256_setzero_si256();
            st->ssat += hsum256_epu32_u64(ssat_v32); ssat_v32 = _mm256_setzero_si256();
            blocks_since_flush = 0u;
        }
    }

    uint64_t sr_lanes[2], sg_lanes[2], sb_lanes[2];
    _mm_storeu_si128((__m128i *)sr_lanes, sr_v64);
    _mm_storeu_si128((__m128i *)sg_lanes, sg_v64);
    _mm_storeu_si128((__m128i *)sb_lanes, sb_v64);
    st->sr += sr_lanes[0] + sr_lanes[1];
    st->sg += sg_lanes[0] + sg_lanes[1];
    st->sb += sb_lanes[0] + sb_lanes[1];
    st->sqr += hsum256_epu32_u64(sqr_v32);
    st->sqg += hsum256_epu32_u64(sqg_v32);
    st->sqb += hsum256_epu32_u64(sqb_v32);
    st->sluma += hsum256_epu32_u64(sluma_v32);
    st->sqluma += hsum256_epu32_u64(sqluma_v32);
    st->ssat += hsum256_epu32_u64(ssat_v32);
    return i;
}
#endif

MUSE_API int muse_fascon_rgb_visual_signature_strided_u8(
    const uint8_t *rgb_ptr,
    size_t n_pixels,
    size_t pixel_stride,
    double *out_mean_rgb3,
    double *out_std_rgb3,
    double *out_luma_mean,
    double *out_luma_std,
    double *out_hsv_sat_mean,
    double *out_hist48
) {
    if (!rgb_ptr || n_pixels == 0u || (pixel_stride != 3u && pixel_stride != 4u)) {
        return -1;
    }
    uint32_t recip_q16[256];
    init_sat_recip_q16(recip_q16);

    uint32_t h0[48], h1[48], h2[48], h3[48];
    memset(h0, 0, sizeof(h0));
    memset(h1, 0, sizeof(h1));
    memset(h2, 0, sizeof(h2));
    memset(h3, 0, sizeof(h3));

    fsc_RgbChannelAccumState st = {0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL, 0ULL};
    size_t done = 0u;

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    if (muse_cpu_has_avx2() && n_pixels >= 16u) {
        done = rgb_sig_avx2_channelized(rgb_ptr, n_pixels, pixel_stride, recip_q16, h0, h1, h2, h3, &st);
    }
#endif

    /* Portable Fascon `0..64` planar channelized kernel for non-AVX2 hosts (ARM64/iOS/Android) */
    if (done + 64u <= n_pixels) {
        uint8_t r_ch[64], g_ch[64], b_ch[64];
        while (done + 64u <= n_pixels) {
            const uint8_t *p = rgb_ptr + done * pixel_stride;
            for (size_t k = 0u; k < 64u; k++, p += pixel_stride) {
                r_ch[k] = p[0];
                g_ch[k] = p[1];
                b_ch[k] = p[2];
            }
            fsc_rgb_channel_stats_64(r_ch, g_ch, b_ch, recip_q16, h0, &st);
            done += 64u;
        }
    }

    /* Tail pixels (< 16 on AVX2, < 64 on portable) */
    const uint8_t *tp = rgb_ptr + done * pixel_stride;
    for (; done < n_pixels; done++, tp += pixel_stride) {
        uint32_t r = tp[0];
        uint32_t g = tp[1];
        uint32_t b = tp[2];
        st.sr += (uint64_t)r;
        st.sg += (uint64_t)g;
        st.sb += (uint64_t)b;
        st.sqr += (uint64_t)(r * r);
        st.sqg += (uint64_t)(g * g);
        st.sqb += (uint64_t)(b * b);
        h0[r >> 4u] += 1u;
        h0[16u + (g >> 4u)] += 1u;
        h0[32u + (b >> 4u)] += 1u;
        uint32_t luma = (r * 19595u + g * 38470u + b * 7471u + 32768u) >> 16u;
        st.sluma += (uint64_t)luma;
        st.sqluma += (uint64_t)(luma * luma);
        uint32_t mx = (r >= g) ? r : g;
        if (b > mx) mx = b;
        uint32_t mn = (r <= g) ? r : g;
        if (b < mn) mn = b;
        if (mx > mn) {
            st.ssat += (uint64_t)(((mx - mn) * recip_q16[mx]) >> 16u);
        }
    }

    const double inv_n = 1.0 / (double)n_pixels;
    const double mr = (double)st.sr * inv_n;
    const double mg = (double)st.sg * inv_n;
    const double mb = (double)st.sb * inv_n;
    double vr = (double)st.sqr * inv_n - mr * mr;
    double vg = (double)st.sqg * inv_n - mg * mg;
    double vb = (double)st.sqb * inv_n - mb * mb;
    if (vr < 0.0) vr = 0.0;
    if (vg < 0.0) vg = 0.0;
    if (vb < 0.0) vb = 0.0;

    const double ml = (double)st.sluma * inv_n;
    double vl = (double)st.sqluma * inv_n - ml * ml;
    if (vl < 0.0) vl = 0.0;

    if (out_mean_rgb3) {
        out_mean_rgb3[0] = mr;
        out_mean_rgb3[1] = mg;
        out_mean_rgb3[2] = mb;
    }
    if (out_std_rgb3) {
        out_std_rgb3[0] = sqrt(vr);
        out_std_rgb3[1] = sqrt(vg);
        out_std_rgb3[2] = sqrt(vb);
    }
    if (out_luma_mean) *out_luma_mean = ml;
    if (out_luma_std) *out_luma_std = sqrt(vl);
    if (out_hsv_sat_mean) *out_hsv_sat_mean = (double)st.ssat * inv_n;
    if (out_hist48) {
        double h48[48];
        fsc_rgb_norm_hist48_4way(h0, h1, h2, h3, inv_n, h48);
        memcpy(out_hist48, h48, sizeof(h48));
    }
    return 0;
}

MUSE_API int muse_fascon_rgb_visual_signature_u8(
    const uint8_t *rgb_ptr,
    size_t n_pixels,
    double *out_mean_rgb3,
    double *out_std_rgb3,
    double *out_luma_mean,
    double *out_luma_std,
    double *out_hsv_sat_mean,
    double *out_hist48
) {
    return muse_fascon_rgb_visual_signature_strided_u8(
        rgb_ptr, n_pixels, 3u,
        out_mean_rgb3, out_std_rgb3, out_luma_mean, out_luma_std, out_hsv_sat_mean, out_hist48
    );
}

/* Pillar 22a & 26: Single-Pass Division-Free RGB Vertical Scrim Compositor + Zero-Copy PIL RGBX32 Output */
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx2")))
static size_t scrim_blend_rgbx_row_avx2(
    const uint8_t * restrict src_rgbx,
    uint8_t * restrict dst_rgbx,
    size_t width,
    uint32_t a,
    uint8_t scrim_r,
    uint8_t scrim_g,
    uint8_t scrim_b
) {
    size_t x = 0u;
    if (a == 0u) {
        const __m256i alpha_ff = _mm256_set1_epi32((int)0xFF000000u);
        for (; x + 8u <= width; x += 8u) {
            __m256i v = _mm256_loadu_si256((const __m256i *)(src_rgbx + x * 4u));
            _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), _mm256_or_si256(v, alpha_ff));
        }
        return x;
    }
    if (a >= 255u) {
        const uint32_t px32 = (uint32_t)scrim_r | ((uint32_t)scrim_g << 8u) | ((uint32_t)scrim_b << 16u) | 0xFF000000u;
        const __m256i fill = _mm256_set1_epi32((int)px32);
        for (; x + 8u <= width; x += 8u) {
            _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), fill);
        }
        return x;
    }
    const uint16_t inv_a = (uint16_t)(255u - a);
    const uint16_t pr = (uint16_t)((uint32_t)scrim_r * a + 128u);
    const uint16_t pg = (uint16_t)((uint32_t)scrim_g * a + 128u);
    const uint16_t pb = (uint16_t)((uint32_t)scrim_b * a + 128u);
    const uint16_t px_a = 65153u; /* (65153 + (65153 >> 8)) >> 8 == 255 */

    const __m256i zero = _mm256_setzero_si256();
    const __m256i inv_vec = _mm256_setr_epi16(
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0
    );
    const __m256i p_vec = _mm256_setr_epi16(
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a
    );

    for (; x + 8u <= width; x += 8u) {
        __m256i v = _mm256_loadu_si256((const __m256i *)(src_rgbx + x * 4u));
        __m256i vlo = _mm256_unpacklo_epi8(v, zero);
        __m256i vhi = _mm256_unpackhi_epi8(v, zero);
        __m256i ylo = _mm256_add_epi16(_mm256_mullo_epi16(vlo, inv_vec), p_vec);
        ylo = _mm256_srli_epi16(_mm256_add_epi16(ylo, _mm256_srli_epi16(ylo, 8)), 8);
        __m256i yhi = _mm256_add_epi16(_mm256_mullo_epi16(vhi, inv_vec), p_vec);
        yhi = _mm256_srli_epi16(_mm256_add_epi16(yhi, _mm256_srli_epi16(yhi, 8)), 8);
        _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), _mm256_packus_epi16(ylo, yhi));
    }
    return x;
}
__attribute__((target("avx2")))
static size_t scrim_blend_rgb24_to_rgbx_row_avx2(
    const uint8_t * restrict src_rgb24,
    uint8_t * restrict dst_rgbx,
    size_t width,
    uint32_t a,
    uint8_t scrim_r,
    uint8_t scrim_g,
    uint8_t scrim_b
) {
    size_t x = 0u;
    const __m256i shuf24_to_32 = _mm256_setr_epi8(
        0, 1, 2, -1,  3, 4, 5, -1,  6, 7, 8, -1,  9, 10, 11, -1,
        0, 1, 2, -1,  3, 4, 5, -1,  6, 7, 8, -1,  9, 10, 11, -1
    );
    if (a == 0u) {
        const __m256i alpha_ff = _mm256_set1_epi32((int)0xFF000000u);
        for (; x + 10u <= width; x += 8u) {
            const uint8_t *p = src_rgb24 + x * 3u;
            __m256i raw = _mm256_set_m128i(
                _mm_loadu_si128((const __m128i *)(p + 12u)),
                _mm_loadu_si128((const __m128i *)(p))
            );
            __m256i v = _mm256_or_si256(_mm256_shuffle_epi8(raw, shuf24_to_32), alpha_ff);
            _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), v);
        }
        return x;
    }
    if (a >= 255u) {
        const uint32_t px32 = (uint32_t)scrim_r | ((uint32_t)scrim_g << 8u) | ((uint32_t)scrim_b << 16u) | 0xFF000000u;
        const __m256i fill = _mm256_set1_epi32((int)px32);
        for (; x + 8u <= width; x += 8u) {
            _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), fill);
        }
        return x;
    }
    const uint16_t inv_a = (uint16_t)(255u - a);
    const uint16_t pr = (uint16_t)((uint32_t)scrim_r * a + 128u);
    const uint16_t pg = (uint16_t)((uint32_t)scrim_g * a + 128u);
    const uint16_t pb = (uint16_t)((uint32_t)scrim_b * a + 128u);
    const uint16_t px_a = 65153u;

    const __m256i zero = _mm256_setzero_si256();
    const __m256i inv_vec = _mm256_setr_epi16(
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0,
        (int16_t)inv_a, (int16_t)inv_a, (int16_t)inv_a, 0
    );
    const __m256i p_vec = _mm256_setr_epi16(
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a,
        (int16_t)pr, (int16_t)pg, (int16_t)pb, (int16_t)px_a
    );

    for (; x + 10u <= width; x += 8u) {
        const uint8_t *p = src_rgb24 + x * 3u;
        __m256i raw = _mm256_set_m128i(
            _mm_loadu_si128((const __m128i *)(p + 12u)),
            _mm_loadu_si128((const __m128i *)(p))
        );
        __m256i v = _mm256_shuffle_epi8(raw, shuf24_to_32);
        __m256i vlo = _mm256_unpacklo_epi8(v, zero);
        __m256i vhi = _mm256_unpackhi_epi8(v, zero);
        __m256i ylo = _mm256_add_epi16(_mm256_mullo_epi16(vlo, inv_vec), p_vec);
        ylo = _mm256_srli_epi16(_mm256_add_epi16(ylo, _mm256_srli_epi16(ylo, 8)), 8);
        __m256i yhi = _mm256_add_epi16(_mm256_mullo_epi16(vhi, inv_vec), p_vec);
        yhi = _mm256_srli_epi16(_mm256_add_epi16(yhi, _mm256_srli_epi16(yhi, 8)), 8);
        _mm256_storeu_si256((__m256i *)(dst_rgbx + x * 4u), _mm256_packus_epi16(ylo, yhi));
    }
    return x;
}
#endif

MUSE_API int muse_fascon_scrim_blend_rgb_to_rgbx_u8(
    const uint8_t *src_ptr,
    size_t src_stride,
    size_t width,
    size_t height,
    uint8_t scrim_r,
    uint8_t scrim_g,
    uint8_t scrim_b,
    const uint8_t *row_alpha,
    uint8_t *out_rgbx
) {
    if (!src_ptr || !row_alpha || !out_rgbx || width == 0u || height == 0u ||
        (src_stride != 3u && src_stride != 4u)) {
        return -1;
    }
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    const int use_avx2 = muse_cpu_has_avx2();
#endif
    const size_t src_row_bytes = width * src_stride;
    const size_t dst_row_bytes = width * 4u;

    for (size_t y = 0u; y < height; y++) {
        const uint8_t *src_row = src_ptr + y * src_row_bytes;
        uint8_t *dst_row = out_rgbx + y * dst_row_bytes;
        uint32_t a = row_alpha[y];
        size_t x = 0u;

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
        if (use_avx2) {
            if (src_stride == 4u && width >= 8u) {
                x = scrim_blend_rgbx_row_avx2(src_row, dst_row, width, a, scrim_r, scrim_g, scrim_b);
            } else if (src_stride == 3u && width >= 10u) {
                x = scrim_blend_rgb24_to_rgbx_row_avx2(src_row, dst_row, width, a, scrim_r, scrim_g, scrim_b);
            }
        }
#endif

        if (a == 0u) {
            for (; x < width; x++) {
                const size_t so = x * src_stride;
                const size_t doff = x * 4u;
                dst_row[doff] = src_row[so];
                dst_row[doff + 1u] = src_row[so + 1u];
                dst_row[doff + 2u] = src_row[so + 2u];
                dst_row[doff + 3u] = 255u;
            }
        } else if (a >= 255u) {
            for (; x < width; x++) {
                const size_t doff = x * 4u;
                dst_row[doff] = scrim_r;
                dst_row[doff + 1u] = scrim_g;
                dst_row[doff + 2u] = scrim_b;
                dst_row[doff + 3u] = 255u;
            }
        } else {
            const uint32_t inv_a = 255u - a;
            const uint32_t pr = (uint32_t)scrim_r * a + 128u;
            const uint32_t pg = (uint32_t)scrim_g * a + 128u;
            const uint32_t pb = (uint32_t)scrim_b * a + 128u;
            if (src_stride == 4u) {
                while (x + 256u <= width) {
                    fsc_scrim_blend_rgbx_block_256(src_row + x * 4u, dst_row + x * 4u, inv_a, pr, pg, pb);
                    x += 256u;
                }
            }
            for (; x < width; x++) {
                const size_t so = x * src_stride;
                const size_t doff = x * 4u;
                uint32_t yr = (uint32_t)src_row[so] * inv_a + pr;
                uint32_t yg = (uint32_t)src_row[so + 1u] * inv_a + pg;
                uint32_t yb = (uint32_t)src_row[so + 2u] * inv_a + pb;
                dst_row[doff] = (uint8_t)((yr + (yr >> 8u)) >> 8u);
                dst_row[doff + 1u] = (uint8_t)((yg + (yg >> 8u)) >> 8u);
                dst_row[doff + 2u] = (uint8_t)((yb + (yb >> 8u)) >> 8u);
                dst_row[doff + 3u] = 255u;
            }
        }
    }
    return 0;
}

MUSE_API int muse_fascon_scrim_blend_rgb_u8(
    const uint8_t *src_rgb,
    size_t width,
    size_t height,
    uint8_t scrim_r,
    uint8_t scrim_g,
    uint8_t scrim_b,
    const uint8_t *row_alpha,
    uint8_t *out_rgb
) {
    if (!src_rgb || !row_alpha || !out_rgb || width == 0u || height == 0u) {
        return -1;
    }
    const size_t row_bytes = width * 3u;
    for (size_t y = 0u; y < height; y++) {
        const uint8_t *src_row = src_rgb + y * row_bytes;
        uint8_t *dst_row = out_rgb + y * row_bytes;
        uint32_t a = row_alpha[y];
        if (a == 0u) {
            if (dst_row != src_row) {
                memcpy(dst_row, src_row, row_bytes);
            }
        } else if (a >= 255u) {
            for (size_t x = 0u; x < width; x++) {
                dst_row[x * 3u] = scrim_r;
                dst_row[x * 3u + 1u] = scrim_g;
                dst_row[x * 3u + 2u] = scrim_b;
            }
        } else {
            const uint32_t inv_a = 255u - a;
            const uint32_t pr = (uint32_t)scrim_r * a + 128u;
            const uint32_t pg = (uint32_t)scrim_g * a + 128u;
            const uint32_t pb = (uint32_t)scrim_b * a + 128u;
            for (size_t x = 0u; x < width; x++) {
                const size_t off = x * 3u;
                uint32_t yr = (uint32_t)src_row[off] * inv_a + pr;
                uint32_t yg = (uint32_t)src_row[off + 1u] * inv_a + pg;
                uint32_t yb = (uint32_t)src_row[off + 2u] * inv_a + pb;
                dst_row[off] = (uint8_t)((yr + (yr >> 8u)) >> 8u);
                dst_row[off + 1u] = (uint8_t)((yg + (yg >> 8u)) >> 8u);
                dst_row[off + 2u] = (uint8_t)((yb + (yb >> 8u)) >> 8u);
            }
        }
    }
    return 0;
}

/* Pillar 22b: Zero-Heap-Explosion Single-Pass 2D Radial-Glow + Vertical-Gradient RGB Backdrop */
MUSE_API int muse_fascon_render_radial_backdrop_rgb_u8(
    size_t width,
    size_t height,
    double cx,
    double cy,
    double rx,
    double ry,
    const int32_t *base_rgb3,
    const int32_t *grad_rgb3,
    const int32_t *glow_rgb3,
    uint8_t *out_rgb
) {
    if (!base_rgb3 || !grad_rgb3 || !glow_rgb3 || !out_rgb ||
        width == 0u || height == 0u || rx <= 0.0 || ry <= 0.0) {
        return -1;
    }
    double dx_stack[2048];
    double *dx_sq = (width <= 2048u) ? dx_stack : (double *)malloc(width * sizeof(double));
    if (!dx_sq) {
        return -2;
    }
    const double inv_rx = 1.0 / rx;
    const double inv_ry = 1.0 / ry;
    for (size_t x = 0u; x < width; x++) {
        double dx = ((double)x - cx) * inv_rx;
        dx_sq[x] = dx * dx;
    }

    const double denom_h = (height > 1u) ? (double)(height - 1u) : 1.0;
    const int32_t b0 = base_rgb3[0], b1 = base_rgb3[1], b2 = base_rgb3[2];
    const double gr0 = (double)grad_rgb3[0], gr1 = (double)grad_rgb3[1], gr2 = (double)grad_rgb3[2];
    const double gl0 = (double)glow_rgb3[0], gl1 = (double)glow_rgb3[1], gl2 = (double)glow_rgb3[2];

    for (size_t y = 0u; y < height; y++) {
        double t = (double)y / denom_h;
        int32_t row_r = b0 + (int32_t)(gr0 * t);
        int32_t row_g = b1 + (int32_t)(gr1 * t);
        int32_t row_b = b2 + (int32_t)(gr2 * t);
        if (row_r < 0) row_r = 0; else if (row_r > 255) row_r = 255;
        if (row_g < 0) row_g = 0; else if (row_g > 255) row_g = 255;
        if (row_b < 0) row_b = 0; else if (row_b > 255) row_b = 255;

        uint8_t *dst_row = out_rgb + y * width * 3u;
        double dy = ((double)y - cy) * inv_ry;
        double dy_sq = dy * dy;

        if (dy_sq >= 1.0) {
            uint8_t ur = (uint8_t)row_r, ug = (uint8_t)row_g, ub = (uint8_t)row_b;
            for (size_t x = 0u; x < width; x++) {
                dst_row[x * 3u] = ur;
                dst_row[x * 3u + 1u] = ug;
                dst_row[x * 3u + 2u] = ub;
            }
        } else {
            for (size_t x = 0u; x < width; x++) {
                double d2 = dx_sq[x] + dy_sq;
                int32_t pr = row_r, pg = row_g, pb = row_b;
                if (d2 < 1.0) {
                    double glow = 1.0 - sqrt(d2);
                    pr += (int32_t)(gl0 * glow);
                    pg += (int32_t)(gl1 * glow);
                    pb += (int32_t)(gl2 * glow);
                    if (pr > 255) pr = 255; else if (pr < 0) pr = 0;
                    if (pg > 255) pg = 255; else if (pg < 0) pg = 0;
                    if (pb > 255) pb = 255; else if (pb < 0) pb = 0;
                }
                dst_row[x * 3u] = (uint8_t)pr;
                dst_row[x * 3u + 1u] = (uint8_t)pg;
                dst_row[x * 3u + 2u] = (uint8_t)pb;
            }
        }
    }
    if (dx_sq != dx_stack) {
        free(dx_sq);
    }
    return 0;
}

/* Pillar 23: Zero-Allocation UTF-8 Tokenizer, Batch 64-Bit SimHash & `bump_arena` Okapi BM25 Top-K */
static inline uint64_t splitmix64_hash(uint64_t x) {
    x ^= x >> 30u;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27u;
    x *= 0x94d049bb133111ebULL;
    x ^= x >> 31u;
    return x;
}

static inline int is_ascii_word_byte(uint8_t b) {
    return (b >= 'a' && b <= 'z') || (b >= 'A' && b <= 'Z') || (b >= '0' && b <= '9') || (b == '_');
}

static inline int decode_cjk_utf8_3b(const uint8_t *p, size_t rem, uint32_t *out_cp) {
    if (rem >= 3u && (p[0] & 0xF0u) == 0xE0u && (p[1] & 0xC0u) == 0x80u && (p[2] & 0xC0u) == 0x80u) {
        uint32_t cp = (((uint32_t)p[0] & 0x0Fu) << 12u)
                    | (((uint32_t)p[1] & 0x3Fu) << 6u)
                    | ((uint32_t)p[2] & 0x3Fu);
        if (cp >= 0x3400u && cp <= 0x9FFFu) {
            *out_cp = cp;
            return 1;
        }
    }
    return 0;
}

static inline void simhash_accum_64(int32_t * restrict weights, uint64_t h) {
    for (int bit = 0; bit < 64; bit++) {
        weights[bit] += (int32_t)(((h >> (unsigned)bit) & 1ULL) * 2ULL) - 1;
    }
}

MUSE_API size_t muse_fascon_simhash64_utf8_batch(
    const uint8_t *utf8_buf,
    const uint32_t *doc_offsets,
    size_t n_docs,
    uint64_t *out_fps
) {
    if (!utf8_buf || !doc_offsets || !out_fps || n_docs == 0u) {
        return 0u;
    }
    for (size_t d = 0u; d < n_docs; d++) {
        size_t pos = (size_t)doc_offsets[d];
        size_t end = (size_t)doc_offsets[d + 1u];
        if (end <= pos) {
            out_fps[d] = 0ULL;
            continue;
        }
        int32_t weights[64];
        memset(weights, 0, sizeof(weights));
        uint64_t prev_h = 0ULL;
        int has_tok = 0;

        while (pos < end) {
            uint8_t b0 = utf8_buf[pos];
            if (is_ascii_word_byte(b0)) {
                uint64_t fnv = 14695981039346656037ULL;
                while (pos < end && is_ascii_word_byte(utf8_buf[pos])) {
                    uint8_t c = utf8_buf[pos];
                    if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                    fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                    pos++;
                }
                uint64_t th = splitmix64_hash(fnv);
                simhash_accum_64(weights, th);
                if (has_tok) {
                    simhash_accum_64(weights, splitmix64_hash(prev_h * 0x9e3779b97f4a7c15ULL + th));
                }
                prev_h = th;
                has_tok = 1;
            } else {
                uint32_t cp = 0u;
                if (decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &cp)) {
                    uint64_t th = splitmix64_hash(0xc6a4a7935bd1e995ULL ^ (uint64_t)cp);
                    simhash_accum_64(weights, th);
                    if (has_tok) {
                        simhash_accum_64(weights, splitmix64_hash(prev_h * 0x9e3779b97f4a7c15ULL + th));
                    }
                    prev_h = th;
                    has_tok = 1;
                    pos += 3u;
                } else {
                    pos++;
                }
            }
        }
        out_fps[d] = has_tok ? fsc_simhash_pack_lanes_64(weights) : 0ULL;
    }
    return n_docs;
}

static inline uint64_t hash_cjk_unigram(uint32_t cp) {
    return splitmix64_hash(0x9e3779b97f4a7c15ULL ^ (uint64_t)cp);
}

static inline uint64_t hash_cjk_bigram(uint32_t cp_a, uint32_t cp_b) {
    return splitmix64_hash(0x517cc1b727220a95ULL ^ (((uint64_t)cp_a << 21u) | (uint64_t)cp_b));
}

/* Extract deduplicated 64-bit lexical query term hashes (ASCII words + CJK unigram/bigrams) */
MUSE_API size_t muse_fascon_tokenize_query_hashes_utf8(
    const uint8_t *utf8_ptr,
    size_t len,
    uint64_t *out_hashes,
    size_t max_hashes
) {
    if (!utf8_ptr || !out_hashes || len == 0u || max_hashes == 0u) {
        return 0u;
    }
    const size_t cap = (max_hashes > 64u) ? 64u : max_hashes;
    size_t count = 0u;
    size_t pos = 0u;

    while (pos < len && count < cap) {
        uint8_t b0 = utf8_ptr[pos];
        if (is_ascii_word_byte(b0)) {
            uint64_t fnv = 14695981039346656037ULL;
            while (pos < len && is_ascii_word_byte(utf8_ptr[pos])) {
                uint8_t c = utf8_ptr[pos];
                if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                pos++;
            }
            uint64_t th = splitmix64_hash(fnv);
            int dup = 0;
            for (size_t k = 0u; k < count; k++) {
                if (out_hashes[k] == th) { dup = 1; break; }
            }
            if (!dup) out_hashes[count++] = th;
        } else {
            uint32_t first_cp = 0u;
            if (decode_cjk_utf8_3b(utf8_ptr + pos, len - pos, &first_cp)) {
                pos += 3u;
                uint32_t prev_cp = first_cp;
                size_t run_len = 1u;
                uint32_t next_cp = 0u;
                while (pos < len && decode_cjk_utf8_3b(utf8_ptr + pos, len - pos, &next_cp)) {
                    run_len++;
                    pos += 3u;
                    if (count < cap) {
                        uint64_t bh = hash_cjk_bigram(prev_cp, next_cp);
                        int dup = 0;
                        for (size_t k = 0u; k < count; k++) {
                            if (out_hashes[k] == bh) { dup = 1; break; }
                        }
                        if (!dup) out_hashes[count++] = bh;
                    }
                    prev_cp = next_cp;
                }
                if (run_len == 1u && count < cap) {
                    uint64_t uh = hash_cjk_unigram(first_cp);
                    int dup = 0;
                    for (size_t k = 0u; k < count; k++) {
                        if (out_hashes[k] == uh) { dup = 1; break; }
                    }
                    if (!dup) out_hashes[count++] = uh;
                }
            } else {
                pos++;
            }
        }
    }
    return count;
}

typedef struct {
    uint32_t doc_idx;
    uint32_t doc_len;
    uint32_t tf_offset;
    uint16_t n_matched;
} MuseBm25HitDoc;

typedef struct {
    uint8_t term_idx;
    uint16_t tf;
} MuseBm25TermTf;

static inline int bm25_ht_lookup(const uint64_t ht_keys[128], const int8_t ht_idx[128], uint64_t h) {
    size_t slot = (size_t)(h & 127ULL);
    while (ht_idx[slot] >= 0) {
        if (ht_keys[slot] == h) {
            return (int)ht_idx[slot];
        }
        slot = (slot + 1u) & 127u;
    }
    return -1;
}

static inline void minheap_f32_sift_down(float *sc, uint32_t *docs, size_t len, size_t idx) {
    while (1) {
        size_t l = idx * 2u + 1u;
        if (l >= len) break;
        size_t r = l + 1u;
        size_t sm = l;
        if (r < len && (sc[r] < sc[l] || (sc[r] == sc[l] && docs[r] > docs[l]))) {
            sm = r;
        }
        if (sc[sm] < sc[idx] || (sc[sm] == sc[idx] && docs[sm] > docs[idx])) {
            float ts = sc[idx]; sc[idx] = sc[sm]; sc[sm] = ts;
            uint32_t td = docs[idx]; docs[idx] = docs[sm]; docs[sm] = td;
            idx = sm;
        } else {
            break;
        }
    }
}

static inline void minheap_f32_push_up(float *sc, uint32_t *docs, size_t idx) {
    while (idx > 0u) {
        size_t p = (idx - 1u) >> 1u;
        if (sc[idx] < sc[p] || (sc[idx] == sc[p] && docs[idx] > docs[p])) {
            float ts = sc[p]; sc[p] = sc[idx]; sc[idx] = ts;
            uint32_t td = docs[p]; docs[p] = docs[idx]; docs[idx] = td;
            idx = p;
        } else {
            break;
        }
    }
}

/* Pillar 23b: Single-Pass UTF-8 Corpus Okapi BM25 Scorer + `bump_arena @bm25_scratch` Top-K */
MUSE_API size_t muse_fascon_bm25_utf8_topk_f32(
    const uint8_t *utf8_buf,
    const uint32_t *doc_offsets,
    size_t n_docs,
    const uint64_t *query_hashes,
    size_t n_terms,
    float k1,
    float b,
    size_t top_k,
    uint32_t *out_indices,
    float *out_scores,
    float *out_all_scores_opt
) {
    if (out_all_scores_opt && n_docs > 0u) {
        memset(out_all_scores_opt, 0, n_docs * sizeof(float));
    }
    if (!utf8_buf || !doc_offsets || !query_hashes || !out_indices || !out_scores ||
        n_docs == 0u || n_terms == 0u || top_k == 0u) {
        return 0u;
    }

    const size_t nt = (n_terms > 64u) ? 64u : n_terms;
    uint64_t ht_keys[128];
    int8_t ht_idx[128];
    for (size_t i = 0u; i < 128u; i++) {
        ht_keys[i] = 0ULL;
        ht_idx[i] = -1;
    }
    for (size_t t = 0u; t < nt; t++) {
        uint64_t h = query_hashes[t];
        size_t slot = (size_t)(h & 127ULL);
        int dup = 0;
        while (ht_idx[slot] >= 0) {
            if (ht_keys[slot] == h) { dup = 1; break; }
            slot = (slot + 1u) & 127u;
        }
        if (!dup) {
            ht_keys[slot] = h;
            ht_idx[slot] = (int8_t)t;
        }
    }

    size_t hit_cap = 1024u;
    size_t hit_cnt = 0u;
    size_t tf_cap = 2048u;
    size_t tf_cnt = 0u;
    MuseBm25HitDoc *hit_docs = (MuseBm25HitDoc *)malloc(hit_cap * sizeof(MuseBm25HitDoc));
    MuseBm25TermTf *tf_pool = (MuseBm25TermTf *)malloc(tf_cap * sizeof(MuseBm25TermTf));
    if (!hit_docs || !tf_pool) {
        free(hit_docs);
        free(tf_pool);
        return 0u;
    }

    uint32_t df[64];
    uint16_t local_tf[64];
    uint8_t touched[64];
    memset(df, 0, sizeof(df));
    memset(local_tf, 0, sizeof(local_tf));
    uint64_t total_dl = 0ULL;

    for (size_t d = 0u; d < n_docs; d++) {
        size_t pos = (size_t)doc_offsets[d];
        size_t end = (size_t)doc_offsets[d + 1u];
        uint32_t dl = 0u;
        size_t n_touched = 0u;

        while (pos < end) {
            uint8_t b0 = utf8_buf[pos];
            if (is_ascii_word_byte(b0)) {
                uint64_t fnv = 14695981039346656037ULL;
                while (pos < end && is_ascii_word_byte(utf8_buf[pos])) {
                    uint8_t c = utf8_buf[pos];
                    if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                    fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                    pos++;
                }
                dl++;
                uint64_t th = splitmix64_hash(fnv);
                if (ht_idx[(size_t)(th & 127ULL)] >= 0) {
                    int tid = bm25_ht_lookup(ht_keys, ht_idx, th);
                    if (tid >= 0) {
                        if (local_tf[tid] == 0u) {
                            touched[n_touched++] = (uint8_t)tid;
                            df[tid]++;
                        }
                        if (local_tf[tid] < 65535u) local_tf[tid]++;
                    }
                }
            } else {
                uint32_t first_cp = 0u;
                if (decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &first_cp)) {
                    pos += 3u;
                    /* Emit unigram so single-char CJK queries also match inside multi-char runs */
                    dl++;
                    uint64_t uh = hash_cjk_unigram(first_cp);
                    if (ht_idx[(size_t)(uh & 127ULL)] >= 0) {
                        int tid = bm25_ht_lookup(ht_keys, ht_idx, uh);
                        if (tid >= 0) {
                            if (local_tf[tid] == 0u) {
                                touched[n_touched++] = (uint8_t)tid;
                                df[tid]++;
                            }
                            if (local_tf[tid] < 65535u) local_tf[tid]++;
                        }
                    }
                    uint32_t prev_cp = first_cp;
                    uint32_t next_cp = 0u;
                    while (pos < end && decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &next_cp)) {
                        pos += 3u;
                        dl++;
                        uint64_t uh2 = hash_cjk_unigram(next_cp);
                        if (ht_idx[(size_t)(uh2 & 127ULL)] >= 0) {
                            int tid = bm25_ht_lookup(ht_keys, ht_idx, uh2);
                            if (tid >= 0) {
                                if (local_tf[tid] == 0u) {
                                    touched[n_touched++] = (uint8_t)tid;
                                    df[tid]++;
                                }
                                if (local_tf[tid] < 65535u) local_tf[tid]++;
                            }
                        }
                        uint64_t bh = hash_cjk_bigram(prev_cp, next_cp);
                        if (ht_idx[(size_t)(bh & 127ULL)] >= 0) {
                            int tid = bm25_ht_lookup(ht_keys, ht_idx, bh);
                            if (tid >= 0) {
                                if (local_tf[tid] == 0u) {
                                    touched[n_touched++] = (uint8_t)tid;
                                    df[tid]++;
                                }
                                if (local_tf[tid] < 65535u) local_tf[tid]++;
                            }
                        }
                        prev_cp = next_cp;
                    }
                } else {
                    pos++;
                }
            }
        }

        total_dl += (uint64_t)dl;
        if (n_touched > 0u) {
            if (hit_cnt >= hit_cap) {
                hit_cap *= 2u;
                MuseBm25HitDoc *nh = (MuseBm25HitDoc *)realloc(hit_docs, hit_cap * sizeof(MuseBm25HitDoc));
                if (!nh) { free(hit_docs); free(tf_pool); return 0u; }
                hit_docs = nh;
            }
            if (tf_cnt + n_touched > tf_cap) {
                while (tf_cnt + n_touched > tf_cap) tf_cap *= 2u;
                MuseBm25TermTf *ntf = (MuseBm25TermTf *)realloc(tf_pool, tf_cap * sizeof(MuseBm25TermTf));
                if (!ntf) { free(hit_docs); free(tf_pool); return 0u; }
                tf_pool = ntf;
            }
            hit_docs[hit_cnt].doc_idx = (uint32_t)d;
            hit_docs[hit_cnt].doc_len = dl;
            hit_docs[hit_cnt].tf_offset = (uint32_t)tf_cnt;
            hit_docs[hit_cnt].n_matched = (uint16_t)n_touched;
            hit_cnt++;

            for (size_t m = 0u; m < n_touched; m++) {
                uint8_t tid = touched[m];
                tf_pool[tf_cnt].term_idx = tid;
                tf_pool[tf_cnt].tf = local_tf[tid];
                tf_cnt++;
                local_tf[tid] = 0u;
            }
        }
    }

    if (hit_cnt == 0u) {
        free(hit_docs);
        free(tf_pool);
        return 0u;
    }

    const float avgdl = (total_dl > 0ULL) ? (float)((double)total_dl / (double)n_docs) : 1.0f;
    const float inv_avgdl = 1.0f / avgdl;
    float idf[64];
    for (size_t t = 0u; t < nt; t++) {
        double df_d = (double)df[t];
        idf[t] = (float)log(1.0 + ((double)n_docs - df_d + 0.5) / (df_d + 0.5));
    }

    const size_t lim_k = (top_k > 256u) ? 256u : ((top_k < hit_cnt) ? top_k : hit_cnt);
    float heap_sc[256];
    uint32_t heap_docs[256];
    size_t heap_len = 0u;
    const float k1_plus_1 = k1 + 1.0f;
    const float one_minus_b = 1.0f - b;

    for (size_t hi = 0u; hi < hit_cnt; hi++) {
        uint32_t doc_id = hit_docs[hi].doc_idx;
        float norm_k = k1 * (one_minus_b + b * ((float)hit_docs[hi].doc_len * inv_avgdl));
        const MuseBm25TermTf *entries = tf_pool + hit_docs[hi].tf_offset;
        size_t nm = (size_t)hit_docs[hi].n_matched;
        float sc = 0.0f;
        for (size_t m = 0u; m < nm; m++) {
            float tf_f = (float)entries[m].tf;
            sc += idf[entries[m].term_idx] * ((tf_f * k1_plus_1) / (tf_f + norm_k));
        }
        if (out_all_scores_opt) {
            out_all_scores_opt[doc_id] = sc;
        }
        if (heap_len < lim_k) {
            heap_sc[heap_len] = sc;
            heap_docs[heap_len] = doc_id;
            minheap_f32_push_up(heap_sc, heap_docs, heap_len);
            heap_len++;
        } else if (sc > heap_sc[0] || (sc == heap_sc[0] && doc_id < heap_docs[0])) {
            heap_sc[0] = sc;
            heap_docs[0] = doc_id;
            minheap_f32_sift_down(heap_sc, heap_docs, lim_k, 0u);
        }
    }

    free(hit_docs);
    free(tf_pool);

    for (size_t i = heap_len; i < 256u; i++) {
        heap_docs[i] = 0u;
        heap_sc[i] = 0.0f;
    }
    uint32_t arena_idx[256];
    float arena_sc[256];
    size_t got = fsc_bm25_arena_topk(heap_docs, heap_sc, heap_len, lim_k, arena_idx, arena_sc);
    if (got > 0u) {
        memcpy(out_indices, arena_idx, got * sizeof(uint32_t));
        memcpy(out_scores, arena_sc, got * sizeof(float));
    }
    return got;
}

static inline void bm12_set(uint64_t bm[64], uint32_t cp) {
    uint32_t low = cp & 0xFFFu;
    bm[low >> 6u] |= (1ULL << (low & 63u));
}

static inline int bm12_test(const uint64_t bm[64], uint32_t cp) {
    uint32_t low = cp & 0xFFFu;
    return (int)((bm[low >> 6u] >> (low & 63u)) & 1ULL);
}

/* Pillar 23c: L1 Bitmap-Filtered Single-Pass Stateless UTF-8 Okapi BM25 + `bump_arena` Top-K */
MUSE_API size_t muse_fascon_bm25_utf8_query_topk_f32(
    const uint8_t *utf8_buf,
    const uint32_t *doc_offsets,
    size_t n_docs,
    const uint8_t *query_utf8,
    size_t query_len,
    float k1,
    float b,
    size_t top_k,
    uint32_t *out_indices,
    float *out_scores,
    float *out_all_scores_opt
) {
    if (out_all_scores_opt && n_docs > 0u) {
        memset(out_all_scores_opt, 0, n_docs * sizeof(float));
    }
    if (!utf8_buf || !doc_offsets || !query_utf8 || !out_indices || !out_scores ||
        n_docs == 0u || query_len == 0u || top_k == 0u) {
        return 0u;
    }

    uint64_t ht_keys[128];
    int8_t ht_idx[128];
    for (size_t i = 0u; i < 128u; i++) {
        ht_keys[i] = 0ULL;
        ht_idx[i] = -1;
    }

    uint64_t ascii_first_mask = 0ULL;
    uint64_t ascii_len_mask = 0ULL;
    uint64_t cjk_uni_bm[64];
    uint64_t cjk_bi1_bm[64];
    uint64_t cjk_bi2_bm[64];
    memset(cjk_uni_bm, 0, sizeof(cjk_uni_bm));
    memset(cjk_bi1_bm, 0, sizeof(cjk_bi1_bm));
    memset(cjk_bi2_bm, 0, sizeof(cjk_bi2_bm));
    int has_ascii = 0, has_uni = 0, has_bi = 0;
    size_t nt = 0u;

    /* Parse query UTF-8 into deduplicated hashes + L1 stack bitmaps */
    size_t qpos = 0u;
    while (qpos < query_len && nt < 64u) {
        uint8_t qb0 = query_utf8[qpos];
        if (is_ascii_word_byte(qb0)) {
            uint8_t first_c = (qb0 >= 'A' && qb0 <= 'Z') ? (uint8_t)(qb0 + 32u) : qb0;
            uint64_t fnv = 14695981039346656037ULL;
            size_t wlen = 0u;
            while (qpos < query_len && is_ascii_word_byte(query_utf8[qpos])) {
                uint8_t c = query_utf8[qpos];
                if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                qpos++;
                wlen++;
            }
            uint64_t th = splitmix64_hash(fnv);
            size_t slot = (size_t)(th & 127ULL);
            int dup = 0;
            while (ht_idx[slot] >= 0) {
                if (ht_keys[slot] == th) { dup = 1; break; }
                slot = (slot + 1u) & 127u;
            }
            if (!dup) {
                ht_keys[slot] = th;
                ht_idx[slot] = (int8_t)nt++;
                has_ascii = 1;
                ascii_first_mask |= (1ULL << (first_c & 63u));
                ascii_len_mask |= (1ULL << (wlen < 63u ? wlen : 63u));
            }
        } else {
            uint32_t first_cp = 0u;
            if (decode_cjk_utf8_3b(query_utf8 + qpos, query_len - qpos, &first_cp)) {
                qpos += 3u;
                uint32_t prev_cp = first_cp;
                size_t run_len = 1u;
                uint32_t next_cp = 0u;
                while (qpos < query_len && decode_cjk_utf8_3b(query_utf8 + qpos, query_len - qpos, &next_cp)) {
                    run_len++;
                    qpos += 3u;
                    if (nt < 64u) {
                        uint64_t bh = hash_cjk_bigram(prev_cp, next_cp);
                        size_t slot = (size_t)(bh & 127ULL);
                        int dup = 0;
                        while (ht_idx[slot] >= 0) {
                            if (ht_keys[slot] == bh) { dup = 1; break; }
                            slot = (slot + 1u) & 127u;
                        }
                        if (!dup) {
                            ht_keys[slot] = bh;
                            ht_idx[slot] = (int8_t)nt++;
                            has_bi = 1;
                            bm12_set(cjk_bi1_bm, prev_cp);
                            bm12_set(cjk_bi2_bm, next_cp);
                        }
                    }
                    prev_cp = next_cp;
                }
                if (run_len == 1u && nt < 64u) {
                    uint64_t uh = hash_cjk_unigram(first_cp);
                    size_t slot = (size_t)(uh & 127ULL);
                    int dup = 0;
                    while (ht_idx[slot] >= 0) {
                        if (ht_keys[slot] == uh) { dup = 1; break; }
                        slot = (slot + 1u) & 127u;
                    }
                    if (!dup) {
                        ht_keys[slot] = uh;
                        ht_idx[slot] = (int8_t)nt++;
                        has_uni = 1;
                        bm12_set(cjk_uni_bm, first_cp);
                    }
                }
            } else {
                qpos++;
            }
        }
    }

    if (nt == 0u) {
        return 0u;
    }

    size_t hit_cap = 1024u;
    size_t hit_cnt = 0u;
    size_t tf_cap = 2048u;
    size_t tf_cnt = 0u;
    MuseBm25HitDoc *hit_docs = (MuseBm25HitDoc *)malloc(hit_cap * sizeof(MuseBm25HitDoc));
    MuseBm25TermTf *tf_pool = (MuseBm25TermTf *)malloc(tf_cap * sizeof(MuseBm25TermTf));
    if (!hit_docs || !tf_pool) {
        free(hit_docs);
        free(tf_pool);
        return 0u;
    }

    uint32_t df[64];
    uint16_t local_tf[64];
    uint8_t touched[64];
    memset(df, 0, sizeof(df));
    memset(local_tf, 0, sizeof(local_tf));
    uint64_t total_dl = 0ULL;

    for (size_t d = 0u; d < n_docs; d++) {
        size_t pos = (size_t)doc_offsets[d];
        size_t end = (size_t)doc_offsets[d + 1u];
        uint32_t dl = 0u;
        size_t n_touched = 0u;

        while (pos < end) {
            uint8_t b0 = utf8_buf[pos];
            if (is_ascii_word_byte(b0)) {
                uint8_t c0 = (b0 >= 'A' && b0 <= 'Z') ? (uint8_t)(b0 + 32u) : b0;
                if (!has_ascii || ((ascii_first_mask >> (c0 & 63u)) & 1ULL) == 0ULL) {
                    pos++;
                    while (pos < end && is_ascii_word_byte(utf8_buf[pos])) pos++;
                    dl++;
                } else {
                    uint64_t fnv = (14695981039346656037ULL ^ (uint64_t)c0) * 1099511628211ULL;
                    size_t wlen = 1u;
                    pos++;
                    while (pos < end && is_ascii_word_byte(utf8_buf[pos])) {
                        uint8_t c = utf8_buf[pos];
                        if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                        fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                        pos++;
                        wlen++;
                    }
                    dl++;
                    if ((ascii_len_mask >> (wlen < 63u ? wlen : 63u)) & 1ULL) {
                        uint64_t th = splitmix64_hash(fnv);
                        if (ht_idx[(size_t)(th & 127ULL)] >= 0) {
                            int tid = bm25_ht_lookup(ht_keys, ht_idx, th);
                            if (tid >= 0) {
                                if (local_tf[tid] == 0u) { touched[n_touched++] = (uint8_t)tid; df[tid]++; }
                                if (local_tf[tid] < 65535u) local_tf[tid]++;
                            }
                        }
                    }
                }
            } else {
                uint32_t first_cp = 0u;
                if (decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &first_cp)) {
                    pos += 3u;
                    dl++;
                    if (has_uni && bm12_test(cjk_uni_bm, first_cp)) {
                        uint64_t uh = hash_cjk_unigram(first_cp);
                        int tid = bm25_ht_lookup(ht_keys, ht_idx, uh);
                        if (tid >= 0) {
                            if (local_tf[tid] == 0u) { touched[n_touched++] = (uint8_t)tid; df[tid]++; }
                            if (local_tf[tid] < 65535u) local_tf[tid]++;
                        }
                    }
                    uint32_t prev_cp = first_cp;
                    uint32_t next_cp = 0u;
                    while (pos < end && decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &next_cp)) {
                        pos += 3u;
                        dl++;
                        if (has_uni && bm12_test(cjk_uni_bm, next_cp)) {
                            uint64_t uh2 = hash_cjk_unigram(next_cp);
                            int tid = bm25_ht_lookup(ht_keys, ht_idx, uh2);
                            if (tid >= 0) {
                                if (local_tf[tid] == 0u) { touched[n_touched++] = (uint8_t)tid; df[tid]++; }
                                if (local_tf[tid] < 65535u) local_tf[tid]++;
                            }
                        }
                        if (has_bi && bm12_test(cjk_bi2_bm, next_cp) && bm12_test(cjk_bi1_bm, prev_cp)) {
                            uint64_t bh = hash_cjk_bigram(prev_cp, next_cp);
                            int tid = bm25_ht_lookup(ht_keys, ht_idx, bh);
                            if (tid >= 0) {
                                if (local_tf[tid] == 0u) { touched[n_touched++] = (uint8_t)tid; df[tid]++; }
                                if (local_tf[tid] < 65535u) local_tf[tid]++;
                            }
                        }
                        prev_cp = next_cp;
                    }
                } else {
                    pos++;
                }
            }
        }

        total_dl += (uint64_t)dl;
        if (n_touched > 0u) {
            if (hit_cnt >= hit_cap) {
                hit_cap *= 2u;
                MuseBm25HitDoc *nh = (MuseBm25HitDoc *)realloc(hit_docs, hit_cap * sizeof(MuseBm25HitDoc));
                if (!nh) { free(hit_docs); free(tf_pool); return 0u; }
                hit_docs = nh;
            }
            if (tf_cnt + n_touched > tf_cap) {
                while (tf_cnt + n_touched > tf_cap) tf_cap *= 2u;
                MuseBm25TermTf *ntf = (MuseBm25TermTf *)realloc(tf_pool, tf_cap * sizeof(MuseBm25TermTf));
                if (!ntf) { free(hit_docs); free(tf_pool); return 0u; }
                tf_pool = ntf;
            }
            hit_docs[hit_cnt].doc_idx = (uint32_t)d;
            hit_docs[hit_cnt].doc_len = dl;
            hit_docs[hit_cnt].tf_offset = (uint32_t)tf_cnt;
            hit_docs[hit_cnt].n_matched = (uint16_t)n_touched;
            hit_cnt++;

            for (size_t m = 0u; m < n_touched; m++) {
                uint8_t tid = touched[m];
                tf_pool[tf_cnt].term_idx = tid;
                tf_pool[tf_cnt].tf = local_tf[tid];
                tf_cnt++;
                local_tf[tid] = 0u;
            }
        }
    }

    if (hit_cnt == 0u) {
        free(hit_docs);
        free(tf_pool);
        return 0u;
    }

    const float avgdl = (total_dl > 0ULL) ? (float)((double)total_dl / (double)n_docs) : 1.0f;
    const float inv_avgdl = 1.0f / avgdl;
    float idf[64];
    for (size_t t = 0u; t < nt; t++) {
        double df_d = (double)df[t];
        idf[t] = (float)log(1.0 + ((double)n_docs - df_d + 0.5) / (df_d + 0.5));
    }

    const size_t lim_k = (top_k > 256u) ? 256u : ((top_k < hit_cnt) ? top_k : hit_cnt);
    float heap_sc[256];
    uint32_t heap_docs[256];
    size_t heap_len = 0u;
    const float k1_plus_1 = k1 + 1.0f;
    const float one_minus_b = 1.0f - b;

    for (size_t hi = 0u; hi < hit_cnt; hi++) {
        uint32_t doc_id = hit_docs[hi].doc_idx;
        float norm_k = k1 * (one_minus_b + b * ((float)hit_docs[hi].doc_len * inv_avgdl));
        const MuseBm25TermTf *entries = tf_pool + hit_docs[hi].tf_offset;
        size_t nm = (size_t)hit_docs[hi].n_matched;
        float sc = 0.0f;
        for (size_t m = 0u; m < nm; m++) {
            float tf_f = (float)entries[m].tf;
            sc += idf[entries[m].term_idx] * ((tf_f * k1_plus_1) / (tf_f + norm_k));
        }
        if (out_all_scores_opt) {
            out_all_scores_opt[doc_id] = sc;
        }
        if (heap_len < lim_k) {
            heap_sc[heap_len] = sc;
            heap_docs[heap_len] = doc_id;
            minheap_f32_push_up(heap_sc, heap_docs, heap_len);
            heap_len++;
        } else if (sc > heap_sc[0] || (sc == heap_sc[0] && doc_id < heap_docs[0])) {
            heap_sc[0] = sc;
            heap_docs[0] = doc_id;
            minheap_f32_sift_down(heap_sc, heap_docs, lim_k, 0u);
        }
    }

    free(hit_docs);
    free(tf_pool);

    for (size_t i = heap_len; i < 256u; i++) {
        heap_docs[i] = 0u;
        heap_sc[i] = 0.0f;
    }
    uint32_t arena_idx[256];
    float arena_sc[256];
    size_t got = fsc_bm25_arena_topk(heap_docs, heap_sc, heap_len, lim_k, arena_idx, arena_sc);
    if (got > 0u) {
        memcpy(out_indices, arena_idx, got * sizeof(uint32_t));
        memcpy(out_scores, arena_sc, got * sizeof(float));
    }
    return got;
}

/* Pillar 23d: Relocatable Pointer-Free CSR Inverted Postings Index Builder & Sub-Millisecond BM25 Scorer */
#define MUSE_BM25_CSR_MAGIC 0x4D423235u

typedef struct {
    uint32_t magic;
    uint32_t n_docs;
    uint32_t ht_cap;
    uint32_t n_postings;
    float avgdl;
    uint32_t off_doc_lens;
    uint32_t off_ht_keys;
    uint32_t off_ht_starts;
    uint32_t off_ht_dfs;
    uint32_t off_post_docs;
    uint32_t off_post_tfs;
    uint32_t total_bytes;
} MuseBm25CsrHeader;

typedef struct {
    uint32_t term_id;
    uint32_t doc_id;
    uint16_t tf;
} MuseBm25RawPosting;

static inline size_t align8_up(size_t v) {
    return (v + 7u) & ~(size_t)7u;
}

static int bm25_build_global_intern(
    uint64_t **io_keys,
    uint32_t **io_ids,
    size_t *io_cap,
    size_t *io_unique,
    uint32_t **io_df,
    size_t *io_df_cap,
    uint64_t hash,
    uint32_t *out_tid
) {
    size_t cap = *io_cap;
    if ((*io_unique + 1u) * 2u > cap) {
        size_t ncap = cap * 2u;
        uint64_t *nkeys = (uint64_t *)calloc(ncap, sizeof(uint64_t));
        uint32_t *nids = (uint32_t *)malloc(ncap * sizeof(uint32_t));
        if (!nkeys || !nids) {
            free(nkeys);
            free(nids);
            return -1;
        }
        memset(nids, 0xFF, ncap * sizeof(uint32_t));
        uint64_t *okeys = *io_keys;
        uint32_t *oids = *io_ids;
        size_t mask = ncap - 1u;
        for (size_t i = 0u; i < cap; i++) {
            if (oids[i] != 0xFFFFFFFFu) {
                size_t s = (size_t)(okeys[i] & (uint64_t)mask);
                while (nids[s] != 0xFFFFFFFFu) s = (s + 1u) & mask;
                nkeys[s] = okeys[i];
                nids[s] = oids[i];
            }
        }
        free(okeys);
        free(oids);
        *io_keys = nkeys;
        *io_ids = nids;
        *io_cap = ncap;
        cap = ncap;
    }

    uint64_t *keys = *io_keys;
    uint32_t *ids = *io_ids;
    size_t mask = cap - 1u;
    size_t slot = (size_t)(hash & (uint64_t)mask);
    while (ids[slot] != 0xFFFFFFFFu) {
        if (keys[slot] == hash) {
            uint32_t tid = ids[slot];
            (*io_df)[tid] += 1u;
            *out_tid = tid;
            return 0;
        }
        slot = (slot + 1u) & mask;
    }
    uint32_t tid = (uint32_t)(*io_unique);
    if ((size_t)tid >= *io_df_cap) {
        size_t ndf_cap = (*io_df_cap) * 2u;
        uint32_t *ndf = (uint32_t *)realloc(*io_df, ndf_cap * sizeof(uint32_t));
        if (!ndf) return -1;
        *io_df = ndf;
        *io_df_cap = ndf_cap;
    }
    keys[slot] = hash;
    ids[slot] = tid;
    (*io_df)[tid] = 1u;
    *io_unique = (size_t)tid + 1u;
    *out_tid = tid;
    return 0;
}

static inline void bm25_doc_local_add(
    uint64_t *l_keys,
    uint16_t *l_tfs,
    uint32_t *l_slots,
    size_t l_mask,
    size_t *io_used,
    uint64_t h
) {
    size_t s = (size_t)(h & (uint64_t)l_mask);
    while (l_tfs[s] != 0u) {
        if (l_keys[s] == h) {
            if (l_tfs[s] < 65535u) l_tfs[s]++;
            return;
        }
        s = (s + 1u) & l_mask;
    }
    l_keys[s] = h;
    l_tfs[s] = 1u;
    l_slots[*io_used] = (uint32_t)s;
    (*io_used)++;
}

MUSE_API size_t muse_fascon_bm25_csr_build_u8(
    const uint8_t *utf8_buf,
    const uint32_t *doc_offsets,
    size_t n_docs,
    uint8_t *out_blob,
    size_t out_cap
) {
    if (!utf8_buf || !doc_offsets || n_docs == 0u) {
        return 0u;
    }

    size_t g_cap = 4096u;
    while (g_cap < n_docs * 8u && g_cap < (1u << 20u)) g_cap *= 2u;
    size_t g_unique = 0u;
    size_t df_cap = g_cap / 2u;
    uint64_t *g_keys = (uint64_t *)calloc(g_cap, sizeof(uint64_t));
    uint32_t *g_ids = (uint32_t *)malloc(g_cap * sizeof(uint32_t));
    uint32_t *g_df = (uint32_t *)malloc(df_cap * sizeof(uint32_t));
    uint32_t *doc_lens = (uint32_t *)malloc(n_docs * sizeof(uint32_t));
    size_t post_cap = (n_docs * 16u > 4096u) ? (n_docs * 16u) : 4096u;
    size_t post_cnt = 0u;
    MuseBm25RawPosting *raw_posts = (MuseBm25RawPosting *)malloc(post_cap * sizeof(MuseBm25RawPosting));

    size_t l_cap = 1024u;
    uint64_t *l_keys = (uint64_t *)calloc(l_cap, sizeof(uint64_t));
    uint16_t *l_tfs = (uint16_t *)calloc(l_cap, sizeof(uint16_t));
    uint32_t *l_slots = (uint32_t *)malloc(l_cap * sizeof(uint32_t));

    if (!g_keys || !g_ids || !g_df || !doc_lens || !raw_posts || !l_keys || !l_tfs || !l_slots) {
        free(g_keys); free(g_ids); free(g_df); free(doc_lens); free(raw_posts);
        free(l_keys); free(l_tfs); free(l_slots);
        return 0u;
    }
    memset(g_ids, 0xFF, g_cap * sizeof(uint32_t));

    uint64_t total_dl = 0ULL;
    for (size_t d = 0u; d < n_docs; d++) {
        size_t pos = (size_t)doc_offsets[d];
        size_t end = (size_t)doc_offsets[d + 1u];
        size_t max_doc_toks = (end > pos) ? ((end - pos) + 4u) : 4u;
        if (max_doc_toks * 2u > l_cap) {
            size_t nl_cap = l_cap;
            while (max_doc_toks * 2u > nl_cap) nl_cap *= 2u;
            uint64_t *nk = (uint64_t *)calloc(nl_cap, sizeof(uint64_t));
            uint16_t *nt = (uint16_t *)calloc(nl_cap, sizeof(uint16_t));
            uint32_t *ns = (uint32_t *)malloc(nl_cap * sizeof(uint32_t));
            if (!nk || !nt || !ns) {
                free(nk); free(nt); free(ns);
                free(g_keys); free(g_ids); free(g_df); free(doc_lens); free(raw_posts);
                free(l_keys); free(l_tfs); free(l_slots);
                return 0u;
            }
            free(l_keys); free(l_tfs); free(l_slots);
            l_keys = nk; l_tfs = nt; l_slots = ns; l_cap = nl_cap;
        }

        size_t l_mask = l_cap - 1u;
        size_t l_used = 0u;
        uint32_t dl = 0u;

        while (pos < end) {
            uint8_t b0 = utf8_buf[pos];
            if (is_ascii_word_byte(b0)) {
                uint64_t fnv = 14695981039346656037ULL;
                while (pos < end && is_ascii_word_byte(utf8_buf[pos])) {
                    uint8_t c = utf8_buf[pos];
                    if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32u);
                    fnv = (fnv ^ (uint64_t)c) * 1099511628211ULL;
                    pos++;
                }
                dl++;
                bm25_doc_local_add(l_keys, l_tfs, l_slots, l_mask, &l_used, splitmix64_hash(fnv));
            } else {
                uint32_t first_cp = 0u;
                if (decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &first_cp)) {
                    pos += 3u;
                    dl++;
                    bm25_doc_local_add(l_keys, l_tfs, l_slots, l_mask, &l_used, hash_cjk_unigram(first_cp));
                    uint32_t prev_cp = first_cp;
                    uint32_t next_cp = 0u;
                    while (pos < end && decode_cjk_utf8_3b(utf8_buf + pos, end - pos, &next_cp)) {
                        pos += 3u;
                        dl++;
                        bm25_doc_local_add(l_keys, l_tfs, l_slots, l_mask, &l_used, hash_cjk_unigram(next_cp));
                        bm25_doc_local_add(l_keys, l_tfs, l_slots, l_mask, &l_used, hash_cjk_bigram(prev_cp, next_cp));
                        prev_cp = next_cp;
                    }
                } else {
                    pos++;
                }
            }
        }

        doc_lens[d] = dl;
        total_dl += (uint64_t)dl;

        if (post_cnt + l_used > post_cap) {
            while (post_cnt + l_used > post_cap) post_cap *= 2u;
            MuseBm25RawPosting *np = (MuseBm25RawPosting *)realloc(raw_posts, post_cap * sizeof(MuseBm25RawPosting));
            if (!np) {
                free(g_keys); free(g_ids); free(g_df); free(doc_lens); free(raw_posts);
                free(l_keys); free(l_tfs); free(l_slots);
                return 0u;
            }
            raw_posts = np;
        }

        for (size_t u = 0u; u < l_used; u++) {
            uint32_t sl = l_slots[u];
            uint64_t th = l_keys[sl];
            uint16_t tf = l_tfs[sl];
            l_tfs[sl] = 0u;
            uint32_t tid = 0u;
            if (bm25_build_global_intern(&g_keys, &g_ids, &g_cap, &g_unique, &g_df, &df_cap, th, &tid) != 0) {
                free(g_keys); free(g_ids); free(g_df); free(doc_lens); free(raw_posts);
                free(l_keys); free(l_tfs); free(l_slots);
                return 0u;
            }
            raw_posts[post_cnt].term_id = tid;
            raw_posts[post_cnt].doc_id = (uint32_t)d;
            raw_posts[post_cnt].tf = tf;
            post_cnt++;
        }
    }

    free(l_keys);
    free(l_tfs);
    free(l_slots);

    size_t ht_cap = 16u;
    while (ht_cap < g_unique * 2u) ht_cap *= 2u;

    size_t off_doc_lens = align8_up(sizeof(MuseBm25CsrHeader));
    size_t off_ht_keys = align8_up(off_doc_lens + n_docs * sizeof(uint32_t));
    size_t off_ht_starts = align8_up(off_ht_keys + ht_cap * sizeof(uint64_t));
    size_t off_ht_dfs = off_ht_starts + ht_cap * sizeof(uint32_t);
    size_t off_post_docs = align8_up(off_ht_dfs + ht_cap * sizeof(uint32_t));
    size_t off_post_tfs = off_post_docs + post_cnt * sizeof(uint32_t);
    size_t total_bytes = align8_up(off_post_tfs + post_cnt * sizeof(uint16_t));

    if (out_blob != NULL && out_cap >= total_bytes) {
        memset(out_blob, 0, total_bytes);
        uint32_t *term_starts = (uint32_t *)malloc((g_unique + 1u) * sizeof(uint32_t));
        uint32_t *term_cursors = (uint32_t *)malloc((g_unique + 1u) * sizeof(uint32_t));
        if (!term_starts || !term_cursors) {
            free(term_starts); free(term_cursors);
            free(g_keys); free(g_ids); free(g_df); free(doc_lens); free(raw_posts);
            return 0u;
        }
        uint32_t acc = 0u;
        for (size_t t = 0u; t < g_unique; t++) {
            term_starts[t] = acc;
            term_cursors[t] = acc;
            acc += g_df[t];
        }

        MuseBm25CsrHeader hdr;
        hdr.magic = MUSE_BM25_CSR_MAGIC;
        hdr.n_docs = (uint32_t)n_docs;
        hdr.ht_cap = (uint32_t)ht_cap;
        hdr.n_postings = (uint32_t)post_cnt;
        hdr.avgdl = (total_dl > 0ULL) ? (float)((double)total_dl / (double)n_docs) : 1.0f;
        hdr.off_doc_lens = (uint32_t)off_doc_lens;
        hdr.off_ht_keys = (uint32_t)off_ht_keys;
        hdr.off_ht_starts = (uint32_t)off_ht_starts;
        hdr.off_ht_dfs = (uint32_t)off_ht_dfs;
        hdr.off_post_docs = (uint32_t)off_post_docs;
        hdr.off_post_tfs = (uint32_t)off_post_tfs;
        hdr.total_bytes = (uint32_t)total_bytes;
        memcpy(out_blob, &hdr, sizeof(hdr));
        memcpy(out_blob + off_doc_lens, doc_lens, n_docs * sizeof(uint32_t));

        uint64_t *dst_keys = (uint64_t *)(out_blob + off_ht_keys);
        uint32_t *dst_starts = (uint32_t *)(out_blob + off_ht_starts);
        uint32_t *dst_dfs = (uint32_t *)(out_blob + off_ht_dfs);
        uint32_t *dst_pdocs = (uint32_t *)(out_blob + off_post_docs);
        uint16_t *dst_ptfs = (uint16_t *)(out_blob + off_post_tfs);

        size_t ht_mask = ht_cap - 1u;
        for (size_t i = 0u; i < g_cap; i++) {
            uint32_t tid = g_ids[i];
            if (tid != 0xFFFFFFFFu) {
                uint64_t kh = g_keys[i];
                size_t s = (size_t)(kh & (uint64_t)ht_mask);
                while (dst_dfs[s] != 0u) s = (s + 1u) & ht_mask;
                dst_keys[s] = kh;
                dst_starts[s] = term_starts[tid];
                dst_dfs[s] = g_df[tid];
            }
        }

        for (size_t p = 0u; p < post_cnt; p++) {
            uint32_t tid = raw_posts[p].term_id;
            uint32_t cur = term_cursors[tid]++;
            dst_pdocs[cur] = raw_posts[p].doc_id;
            dst_ptfs[cur] = raw_posts[p].tf;
        }

        free(term_starts);
        free(term_cursors);
    }

    free(g_keys);
    free(g_ids);
    free(g_df);
    free(doc_lens);
    free(raw_posts);
    return total_bytes;
}

MUSE_API size_t muse_fascon_bm25_csr_topk_f32(
    const uint8_t *csr_blob,
    size_t csr_len,
    const uint8_t *query_utf8,
    size_t query_len,
    float k1,
    float b,
    size_t top_k,
    uint32_t *out_indices,
    float *out_scores,
    float *out_all_scores_opt
) {
    if (!csr_blob || csr_len < sizeof(MuseBm25CsrHeader) || !query_utf8 || !out_indices || !out_scores ||
        query_len == 0u || top_k == 0u) {
        return 0u;
    }
    MuseBm25CsrHeader hdr;
    memcpy(&hdr, csr_blob, sizeof(hdr));
    if (hdr.magic != MUSE_BM25_CSR_MAGIC || hdr.n_docs == 0u || hdr.ht_cap == 0u ||
        (size_t)hdr.total_bytes > csr_len) {
        return 0u;
    }
    const size_t n_docs = (size_t)hdr.n_docs;
    if (out_all_scores_opt) {
        memset(out_all_scores_opt, 0, n_docs * sizeof(float));
    }

    uint64_t q_hashes[64];
    size_t nt = muse_fascon_tokenize_query_hashes_utf8(query_utf8, query_len, q_hashes, 64u);
    if (nt == 0u) {
        return 0u;
    }

    const uint32_t *doc_lens = (const uint32_t *)(csr_blob + hdr.off_doc_lens);
    const uint64_t *ht_keys = (const uint64_t *)(csr_blob + hdr.off_ht_keys);
    const uint32_t *ht_starts = (const uint32_t *)(csr_blob + hdr.off_ht_starts);
    const uint32_t *ht_dfs = (const uint32_t *)(csr_blob + hdr.off_ht_dfs);
    const uint32_t *post_docs = (const uint32_t *)(csr_blob + hdr.off_post_docs);
    const uint16_t *post_tfs = (const uint16_t *)(csr_blob + hdr.off_post_tfs);
    const size_t ht_mask = (size_t)hdr.ht_cap - 1u;

    uint32_t m_starts[64];
    uint32_t m_dfs[64];
    float m_idfs[64];
    size_t m_cnt = 0u;
    size_t max_hits = 0u;
    for (size_t t = 0u; t < nt; t++) {
        uint64_t qh = q_hashes[t];
        size_t s = (size_t)(qh & (uint64_t)ht_mask);
        while (ht_dfs[s] != 0u) {
            if (ht_keys[s] == qh) {
                uint32_t df_v = ht_dfs[s];
                m_starts[m_cnt] = ht_starts[s];
                m_dfs[m_cnt] = df_v;
                double df_d = (double)df_v;
                m_idfs[m_cnt] = (float)log(1.0 + ((double)n_docs - df_d + 0.5) / (df_d + 0.5));
                m_cnt++;
                max_hits += (size_t)df_v;
                break;
            }
            s = (s + 1u) & ht_mask;
        }
    }
    if (m_cnt == 0u) {
        return 0u;
    }

    float *acc_scores = out_all_scores_opt ? out_all_scores_opt : (float *)calloc(n_docs, sizeof(float));
    size_t touched_cap = (max_hits < n_docs) ? max_hits : n_docs;
    uint32_t *touched_docs = (uint32_t *)malloc(touched_cap * sizeof(uint32_t));
    if (!acc_scores || !touched_docs) {
        if (!out_all_scores_opt) free(acc_scores);
        free(touched_docs);
        return 0u;
    }

    const float inv_avgdl = (hdr.avgdl > 0.0f) ? (1.0f / hdr.avgdl) : 1.0f;
    const float k1_plus_1 = k1 + 1.0f;
    const float k1_base = k1 * (1.0f - b);
    const float k1_b_inv = k1 * b * inv_avgdl;
    size_t hit_cnt = 0u;

    for (size_t m = 0u; m < m_cnt; m++) {
        uint32_t p_start = m_starts[m];
        uint32_t p_end = p_start + m_dfs[m];
        float idf_v = m_idfs[m];
        for (uint32_t p = p_start; p < p_end; p++) {
            uint32_t doc_id = post_docs[p];
            float tf_f = (float)post_tfs[p];
            float norm_k = k1_base + k1_b_inv * (float)doc_lens[doc_id];
            float add_sc = idf_v * ((tf_f * k1_plus_1) / (tf_f + norm_k));
            float prev = acc_scores[doc_id];
            if (prev == 0.0f && add_sc > 0.0f) {
                touched_docs[hit_cnt++] = doc_id;
            }
            acc_scores[doc_id] = prev + add_sc;
        }
    }

    if (hit_cnt == 0u) {
        if (!out_all_scores_opt) free(acc_scores);
        free(touched_docs);
        return 0u;
    }

    const size_t lim_k = (top_k > 256u) ? 256u : ((top_k < hit_cnt) ? top_k : hit_cnt);
    float heap_sc[256];
    uint32_t heap_docs[256];
    size_t heap_len = 0u;

    for (size_t i = 0u; i < hit_cnt; i++) {
        uint32_t doc_id = touched_docs[i];
        float sc = acc_scores[doc_id];
        if (heap_len < lim_k) {
            heap_sc[heap_len] = sc;
            heap_docs[heap_len] = doc_id;
            minheap_f32_push_up(heap_sc, heap_docs, heap_len);
            heap_len++;
        } else if (sc > heap_sc[0] || (sc == heap_sc[0] && doc_id < heap_docs[0])) {
            heap_sc[0] = sc;
            heap_docs[0] = doc_id;
            minheap_f32_sift_down(heap_sc, heap_docs, lim_k, 0u);
        }
    }

    if (!out_all_scores_opt) free(acc_scores);
    free(touched_docs);

    for (size_t i = heap_len; i < 256u; i++) {
        heap_docs[i] = 0u;
        heap_sc[i] = 0.0f;
    }
    uint32_t arena_idx[256];
    float arena_sc[256];
    size_t got = fsc_bm25_arena_topk(heap_docs, heap_sc, heap_len, lim_k, arena_idx, arena_sc);
    if (got > 0u) {
        memcpy(out_indices, arena_idx, got * sizeof(uint32_t));
        memcpy(out_scores, arena_sc, got * sizeof(float));
    }
    return got;
}

/* Pillar 24: Fused Single-Pass Coupled-Phasor Dual-Persona Podcast Episode PCM16 Synthesizer */
static inline int16_t clamp_podcast_pcm16(double sample) {
    int64_t iv = (int64_t)(sample * 26000.0);
    if (iv > 32767) iv = 32767;
    else if (iv < -32767) iv = -32767;
    return (int16_t)iv;
}

MUSE_API size_t muse_fascon_synth_podcast_episode_i16(
    int sample_rate,
    double host_a_hz,
    double host_b_hz,
    const uint8_t *turn_sides,
    const uint32_t *turn_samples,
    size_t n_turns,
    size_t pause_samples,
    int16_t *out_stereo_pcm,
    size_t out_frames_cap
) {
    if (!out_stereo_pcm || sample_rate <= 0 || out_frames_cap == 0u ||
        (n_turns > 0u && (!turn_sides || !turn_samples))) {
        return 0u;
    }
    const double sr_d = (double)sample_rate;
    const double inv_sr = 1.0 / sr_d;
    const size_t intro_n = (size_t)(sr_d * 0.55);
    const size_t outro_n = (size_t)(sr_d * 0.45);
    size_t total_needed = intro_n + outro_n;
    for (size_t t = 0u; t < n_turns; t++) {
        total_needed += (size_t)turn_samples[t] + pause_samples;
    }
    if (out_frames_cap < total_needed) {
        return 0u;
    }

    size_t cursor = 0u;

    /* 1. Studio intro warm triad chime (0.55s): coupled phasor oscillators + multiplicative decay */
    {
        const double dw0 = MUSE_TWO_PI * 293.66 * inv_sr;
        const double dw1 = MUSE_TWO_PI * 440.0 * inv_sr;
        const double dw2 = MUSE_TWO_PI * 587.33 * inv_sr;
        const double dw_env = (3.14159265358979323846 / 0.55) * inv_sr;
        const double dc0 = cos(dw0), ds0 = sin(dw0);
        const double dc1 = cos(dw1), ds1 = sin(dw1);
        const double dc2 = cos(dw2), ds2 = sin(dw2);
        const double dc_e = cos(dw_env), ds_e = sin(dw_env);
        const double decay_step = exp(-2.2 * inv_sr);

        double s0 = 0.0, c0 = 1.0, s1 = 0.0, c1 = 1.0, s2 = 0.0, c2 = 1.0;
        double se = 0.0, ce = 1.0;
        double exp_e = 1.0;

        for (size_t i = 0u; i < intro_n; i++) {
            if ((i & 4095u) == 0u) {
                double di = (double)i;
                s0 = sin(dw0 * di); c0 = cos(dw0 * di);
                s1 = sin(dw1 * di); c1 = cos(dw1 * di);
                s2 = sin(dw2 * di); c2 = cos(dw2 * di);
                double ang_e = dw_env * di;
                if (ang_e > 3.14159265358979323846) ang_e = 3.14159265358979323846;
                se = sin(ang_e); ce = cos(ang_e);
                exp_e = exp(-2.2 * di * inv_sr);
            }
            double env = se * exp_e;
            double sig = (0.45 * s0 + 0.32 * s1 + 0.23 * s2) * env * 0.9;
            int16_t pcm = clamp_podcast_pcm16(sig);
            out_stereo_pcm[cursor * 2u] = pcm;
            out_stereo_pcm[cursor * 2u + 1u] = pcm;
            cursor++;

            double ts;
            ts = s0 * dc0 + c0 * ds0; c0 = c0 * dc0 - s0 * ds0; s0 = ts;
            ts = s1 * dc1 + c1 * ds1; c1 = c1 * dc1 - s1 * ds1; s1 = ts;
            ts = s2 * dc2 + c2 * ds2; c2 = c2 * dc2 - s2 * ds2; s2 = ts;
            if ((double)(i + 1u) * inv_sr <= 0.55) {
                ts = se * dc_e + ce * ds_e; ce = ce * dc_e - se * ds_e; se = ts;
            } else {
                se = 0.0; ce = -1.0;
            }
            exp_e *= decay_step;
        }
    }

    /* 2. Dual-persona prosodic dialogue turns + stereo pan + pauses */
    const double dw_lfo = MUSE_TWO_PI * 1.8 * inv_sr;
    const double dc_lfo = cos(dw_lfo), ds_lfo = sin(dw_lfo);
    const double inv_900 = 1.0 / 900.0;

    for (size_t idx = 0u; idx < n_turns; idx++) {
        const int is_b = (turn_sides[idx] != 0u);
        const double base_f = is_b ? host_b_hz : host_a_hz;
        const double pan_l = is_b ? 0.42 : 0.85;
        const double pan_r = is_b ? 0.85 : 0.42;
        const double syl_rate = is_b ? 4.2 : 5.4;
        const size_t n = (size_t)turn_samples[idx];
        const double dw_syl = MUSE_TWO_PI * syl_rate * inv_sr;
        const double dc_syl = cos(dw_syl), ds_syl = sin(dw_syl);
        const double idx_d = (double)idx;

        double s_syl = 0.0, c_syl = 1.0;
        double s_lfo = 0.0, c_lfo = 1.0;
        double ph_blk[256];
        double env_blk[256];
        double sin_blk[256];
        double cos_blk[256];

        size_t pos_i = 0u;
        while (pos_i < n) {
            size_t blk = ((n - pos_i) >= 256u) ? 256u : (n - pos_i);
            for (size_t k = 0u; k < blk; k++) {
                size_t i = pos_i + k;
                if ((i & 4095u) == 0u) {
                    double di = (double)i;
                    s_syl = sin(dw_syl * di); c_syl = cos(dw_syl * di);
                    s_lfo = sin(dw_lfo * di + idx_d); c_lfo = cos(dw_lfo * di + idx_d);
                }
                double t = (double)i * inv_sr;
                double fi = (double)i * inv_900;
                double fo = (double)(n - i) * inv_900;
                double fade = (fi < fo) ? fi : fo;
                if (fade > 1.0) fade = 1.0;

                double syllable_env = 0.55 + 0.45 * s_syl;
                double pitch_mod = base_f * (1.0 + 0.06 * s_lfo);
                ph_blk[k] = MUSE_TWO_PI * pitch_mod * t;
                env_blk[k] = fade * syllable_env * 0.48;

                double ts;
                ts = s_syl * dc_syl + c_syl * ds_syl; c_syl = c_syl * dc_syl - s_syl * ds_syl; s_syl = ts;
                ts = s_lfo * dc_lfo + c_lfo * ds_lfo; c_lfo = c_lfo * dc_lfo - s_lfo * ds_lfo; s_lfo = ts;
            }
            for (size_t k = blk; k < 256u; k++) {
                ph_blk[k] = 0.0;
            }
            /* Vectorized 0..256 zero-bounds-check Fascon polynomial sincos + Chebyshev 2nd/3rd harmonics */
            fsc_sincos_batch_256(ph_blk, sin_blk, cos_blk);
            for (size_t k = 0u; k < blk; k++) {
                double sh1 = sin_blk[k];
                double ch1 = cos_blk[k];
                double sh2 = 2.0 * sh1 * ch1;
                double sh3 = sh1 * (4.0 * ch1 * ch1 - 1.0);
                double voice_wave = (0.55 * sh1 + 0.28 * sh2 + 0.14 * sh3) * env_blk[k];
                out_stereo_pcm[cursor * 2u] = clamp_podcast_pcm16(voice_wave * pan_l);
                out_stereo_pcm[cursor * 2u + 1u] = clamp_podcast_pcm16(voice_wave * pan_r);
                cursor++;
            }
            pos_i += blk;
        }

        if (pause_samples > 0u) {
            memset(out_stereo_pcm + cursor * 2u, 0, pause_samples * 2u * sizeof(int16_t));
            cursor += pause_samples;
        }
    }

    /* 3. Closing resonance chord (0.45s) */
    {
        const double dw0 = MUSE_TWO_PI * 220.0 * inv_sr;
        const double dw1 = MUSE_TWO_PI * 329.63 * inv_sr;
        const double dc0 = cos(dw0), ds0 = sin(dw0);
        const double dc1 = cos(dw1), ds1 = sin(dw1);
        const double decay_step = exp(-4.0 * inv_sr);

        double s0 = 0.0, c0 = 1.0, s1 = 0.0, c1 = 1.0;
        double exp_e = 1.0;

        for (size_t i = 0u; i < outro_n; i++) {
            if ((i & 4095u) == 0u) {
                double di = (double)i;
                s0 = sin(dw0 * di); c0 = cos(dw0 * di);
                s1 = sin(dw1 * di); c1 = cos(dw1 * di);
                exp_e = exp(-4.0 * di * inv_sr);
            }
            double sig = (0.5 * s0 + 0.35 * s1) * exp_e * 0.8;
            int16_t pcm = clamp_podcast_pcm16(sig);
            out_stereo_pcm[cursor * 2u] = pcm;
            out_stereo_pcm[cursor * 2u + 1u] = pcm;
            cursor++;

            double ts;
            ts = s0 * dc0 + c0 * ds0; c0 = c0 * dc0 - s0 * ds0; s0 = ts;
            ts = s1 * dc1 + c1 * ds1; c1 = c1 * dc1 - s1 * ds1; s1 = ts;
            exp_e *= decay_step;
        }
    }

    return cursor;
}

/* Pillar 25: Zero-Bounds-Check 0..4096 Fast JSONL Record Counter & Reverse-Tail Line Scanner */
static inline int is_jsonl_ws(uint8_t b) {
    return (b == 32u || b == 9u || b == 13u);
}

MUSE_API size_t muse_fascon_jsonl_tail_scan_u8(
    const uint8_t *buf,
    size_t len,
    size_t limit,
    uint32_t *out_starts,
    uint32_t *out_lens,
    uint64_t *out_total_records
) {
    if (!buf || len == 0u) {
        if (out_total_records) *out_total_records = 0ULL;
        return 0u;
    }

    if (out_total_records) {
        fsc_JsonlLineCountState st = {0u, 0ULL};
        size_t pos = 0u;
        while (pos + 4096u <= len) {
            fsc_jsonl_count_lines_4096(buf + pos, &st);
            pos += 4096u;
        }
        if (pos < len) {
            uint8_t tail[4096];
            size_t rem = len - pos;
            memset(tail, 0, sizeof(tail));
            memcpy(tail, buf + pos, rem);
            fsc_jsonl_count_lines_tail(tail, rem, &st);
        }
        if (st.in_line == 1u) {
            st.line_count += 1ULL;
        }
        *out_total_records = st.line_count;
    }

    if (limit == 0u || !out_starts || !out_lens) {
        return 0u;
    }

    /* Walk backwards from EOF to extract the last `limit` non-whitespace JSONL lines (newest-first) */
    size_t found = 0u;
    size_t cur = len;
    while (cur > 0u && found < limit) {
        while (cur > 0u && (buf[cur - 1u] == 10u || is_jsonl_ws(buf[cur - 1u]))) {
            cur--;
        }
        if (cur == 0u) break;
        size_t line_end = cur;
        while (cur > 0u && buf[cur - 1u] != 10u) {
            cur--;
        }
        size_t line_start = cur;
        while (line_start < line_end && is_jsonl_ws(buf[line_start])) {
            line_start++;
        }
        if (line_end > line_start) {
            out_starts[found] = (uint32_t)line_start;
            out_lens[found] = (uint32_t)(line_end - line_start);
            found++;
        }
    }
    return found;
}

/* ───── Phase 6 Deepening: 50k-500k Native Fascon IVF Spherical K-Means & Counting-Sort Partitioner ───── */

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <pthread.h>
#include <unistd.h>
#endif

static size_t muse_ivf_bounded_workers(size_t n_rows) {
    if (n_rows < 24576u) {
        return 1u;
    }
    size_t cores = 1u;
#if defined(_WIN32)
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    if (si.dwNumberOfProcessors > 1u) {
        cores = (size_t)si.dwNumberOfProcessors;
    }
#else
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    if (n > 1L) {
        cores = (size_t)n;
    }
#endif
    if (cores > 8u) cores = 8u;
    size_t max_by_rows = n_rows / 8192u;
    if (max_by_rows < 1u) max_by_rows = 1u;
    if (cores > max_by_rows) cores = max_by_rows;
    return cores;
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx2")))
static inline float dot_f32_avx2_fast(const float * restrict a, const float * restrict b, size_t dim) {
    __m256 acc0 = _mm256_setzero_ps();
    __m256 acc1 = _mm256_setzero_ps();
    size_t d = 0u;
    for (; d + 16u <= dim; d += 16u) {
        acc0 = _mm256_add_ps(acc0, _mm256_mul_ps(_mm256_loadu_ps(a + d), _mm256_loadu_ps(b + d)));
        acc1 = _mm256_add_ps(acc1, _mm256_mul_ps(_mm256_loadu_ps(a + d + 8u), _mm256_loadu_ps(b + d + 8u)));
    }
    for (; d + 8u <= dim; d += 8u) {
        acc0 = _mm256_add_ps(acc0, _mm256_mul_ps(_mm256_loadu_ps(a + d), _mm256_loadu_ps(b + d)));
    }
    __m256 sum8 = _mm256_add_ps(acc0, acc1);
    __m128 sum4 = _mm_add_ps(_mm256_castps256_ps128(sum8), _mm256_extractf128_ps(sum8, 1));
    sum4 = _mm_hadd_ps(sum4, sum4);
    sum4 = _mm_hadd_ps(sum4, sum4);
    float total = _mm_cvtss_f32(sum4);
    for (; d < dim; d++) {
        total += a[d] * b[d];
    }
    return total;
}
#endif

static inline float dot_f32_no_memset(const float * restrict a, const float * restrict b, size_t dim, int use_avx2) {
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    if (use_avx2) {
        return dot_f32_avx2_fast(a, b, dim);
    }
#else
    (void)use_avx2;
#endif
    float d = 0.0f;
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        d += fsc_vec_dot_only_256(a + pos, b + pos);
        pos += 256u;
    }
    for (; pos < dim; pos++) {
        d += a[pos] * b[pos];
    }
    return d;
}

static void vec_axpy_f32_span(float * restrict dst, const float * restrict src, float scale, size_t dim) {
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        fsc_vec_axpy_256(dst + pos, src + pos, scale);
        pos += 256u;
    }
    for (; pos < dim; pos++) {
        dst[pos] += src[pos] * scale;
    }
}

static void vec_scale_f32_span(float * restrict dst, float scale, size_t dim) {
    size_t pos = 0u;
    while (pos + 256u <= dim) {
        fsc_vec_scale_inplace_256(dst + pos, scale);
        pos += 256u;
    }
    for (; pos < dim; pos++) {
        dst[pos] *= scale;
    }
}

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
__attribute__((target("avx2")))
static inline void widen_i8_to_i16_padded_avx2(const int8_t * restrict src, int16_t * restrict dst, size_t dim, size_t dim_pad16) {
    const size_t dim16 = dim & ~(size_t)15u;
    size_t d = 0u;
    for (; d < dim16; d += 16u) {
        _mm256_storeu_si256((__m256i *)(dst + d), _mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i *)(src + d))));
    }
    for (; d < dim; d++) {
        dst[d] = (int16_t)src[d];
    }
    for (; d < dim_pad16; d++) {
        dst[d] = 0;
    }
}

__attribute__((target("avx2")))
static void ivf_assign_slice_i8_avx2(
    const int8_t * restrict q_matrix_i8,
    size_t r_start,
    size_t r_end,
    size_t dim,
    const int16_t * restrict cent_i16_padded,
    size_t dim_pad16,
    size_t n_buckets,
    uint16_t * restrict out_assign,
    uint32_t * restrict out_bucket_counts
) {
    int16_t r_stack[4u * 512u];
    int16_t *r_buf = (dim_pad16 <= 512u) ? r_stack : (int16_t *)malloc(4u * dim_pad16 * sizeof(int16_t));
    if (!r_buf) {
        return;
    }
    int16_t *r0_16 = r_buf;
    int16_t *r1_16 = r_buf + dim_pad16;
    int16_t *r2_16 = r_buf + 2u * dim_pad16;
    int16_t *r3_16 = r_buf + 3u * dim_pad16;

    size_t r = r_start;
    /* 4-Row x 4-Centroid register-blocked AVX2 GEMM tile (reuses centroid L1 loads 4x across rows) */
    for (; r + 4u <= r_end; r += 4u) {
        widen_i8_to_i16_padded_avx2(q_matrix_i8 + (r + 0u) * dim, r0_16, dim, dim_pad16);
        widen_i8_to_i16_padded_avx2(q_matrix_i8 + (r + 1u) * dim, r1_16, dim, dim_pad16);
        widen_i8_to_i16_padded_avx2(q_matrix_i8 + (r + 2u) * dim, r2_16, dim, dim_pad16);
        widen_i8_to_i16_padded_avx2(q_matrix_i8 + (r + 3u) * dim, r3_16, dim, dim_pad16);

        int32_t best_sc0 = INT32_MIN, best_sc1 = INT32_MIN, best_sc2 = INT32_MIN, best_sc3 = INT32_MIN;
        uint16_t best_b0 = 0u, best_b1 = 0u, best_b2 = 0u, best_b3 = 0u;
        size_t b = 0u;

        for (; b + 4u <= n_buckets; b += 4u) {
            const int16_t *c0 = cent_i16_padded + (b + 0u) * dim_pad16;
            const int16_t *c1 = cent_i16_padded + (b + 1u) * dim_pad16;
            const int16_t *c2 = cent_i16_padded + (b + 2u) * dim_pad16;
            const int16_t *c3 = cent_i16_padded + (b + 3u) * dim_pad16;

            __m256i a00 = _mm256_setzero_si256(), a01 = _mm256_setzero_si256(), a02 = _mm256_setzero_si256(), a03 = _mm256_setzero_si256();
            __m256i a10 = _mm256_setzero_si256(), a11 = _mm256_setzero_si256(), a12 = _mm256_setzero_si256(), a13 = _mm256_setzero_si256();
            __m256i a20 = _mm256_setzero_si256(), a21 = _mm256_setzero_si256(), a22 = _mm256_setzero_si256(), a23 = _mm256_setzero_si256();
            __m256i a30 = _mm256_setzero_si256(), a31 = _mm256_setzero_si256(), a32 = _mm256_setzero_si256(), a33 = _mm256_setzero_si256();

            for (size_t k = 0u; k < dim_pad16; k += 16u) {
                __m256i vc0 = _mm256_loadu_si256((const __m256i *)(c0 + k));
                __m256i vc1 = _mm256_loadu_si256((const __m256i *)(c1 + k));
                __m256i vc2 = _mm256_loadu_si256((const __m256i *)(c2 + k));
                __m256i vc3 = _mm256_loadu_si256((const __m256i *)(c3 + k));

                __m256i vr0 = _mm256_loadu_si256((const __m256i *)(r0_16 + k));
                a00 = _mm256_add_epi32(a00, _mm256_madd_epi16(vr0, vc0));
                a01 = _mm256_add_epi32(a01, _mm256_madd_epi16(vr0, vc1));
                a02 = _mm256_add_epi32(a02, _mm256_madd_epi16(vr0, vc2));
                a03 = _mm256_add_epi32(a03, _mm256_madd_epi16(vr0, vc3));

                __m256i vr1 = _mm256_loadu_si256((const __m256i *)(r1_16 + k));
                a10 = _mm256_add_epi32(a10, _mm256_madd_epi16(vr1, vc0));
                a11 = _mm256_add_epi32(a11, _mm256_madd_epi16(vr1, vc1));
                a12 = _mm256_add_epi32(a12, _mm256_madd_epi16(vr1, vc2));
                a13 = _mm256_add_epi32(a13, _mm256_madd_epi16(vr1, vc3));

                __m256i vr2 = _mm256_loadu_si256((const __m256i *)(r2_16 + k));
                a20 = _mm256_add_epi32(a20, _mm256_madd_epi16(vr2, vc0));
                a21 = _mm256_add_epi32(a21, _mm256_madd_epi16(vr2, vc1));
                a22 = _mm256_add_epi32(a22, _mm256_madd_epi16(vr2, vc2));
                a23 = _mm256_add_epi32(a23, _mm256_madd_epi16(vr2, vc3));

                __m256i vr3 = _mm256_loadu_si256((const __m256i *)(r3_16 + k));
                a30 = _mm256_add_epi32(a30, _mm256_madd_epi16(vr3, vc0));
                a31 = _mm256_add_epi32(a31, _mm256_madd_epi16(vr3, vc1));
                a32 = _mm256_add_epi32(a32, _mm256_madd_epi16(vr3, vc2));
                a33 = _mm256_add_epi32(a33, _mm256_madd_epi16(vr3, vc3));
            }

            int32_t s0[4], s1[4], s2[4], s3[4];
            __m256i h0 = _mm256_hadd_epi32(_mm256_hadd_epi32(a00, a01), _mm256_hadd_epi32(a02, a03));
            _mm_storeu_si128((__m128i *)s0, _mm_add_epi32(_mm256_castsi256_si128(h0), _mm256_extracti128_si256(h0, 1)));
            if (s0[0] > best_sc0) { best_sc0 = s0[0]; best_b0 = (uint16_t)(b + 0u); }
            if (s0[1] > best_sc0) { best_sc0 = s0[1]; best_b0 = (uint16_t)(b + 1u); }
            if (s0[2] > best_sc0) { best_sc0 = s0[2]; best_b0 = (uint16_t)(b + 2u); }
            if (s0[3] > best_sc0) { best_sc0 = s0[3]; best_b0 = (uint16_t)(b + 3u); }

            __m256i h1 = _mm256_hadd_epi32(_mm256_hadd_epi32(a10, a11), _mm256_hadd_epi32(a12, a13));
            _mm_storeu_si128((__m128i *)s1, _mm_add_epi32(_mm256_castsi256_si128(h1), _mm256_extracti128_si256(h1, 1)));
            if (s1[0] > best_sc1) { best_sc1 = s1[0]; best_b1 = (uint16_t)(b + 0u); }
            if (s1[1] > best_sc1) { best_sc1 = s1[1]; best_b1 = (uint16_t)(b + 1u); }
            if (s1[2] > best_sc1) { best_sc1 = s1[2]; best_b1 = (uint16_t)(b + 2u); }
            if (s1[3] > best_sc1) { best_sc1 = s1[3]; best_b1 = (uint16_t)(b + 3u); }

            __m256i h2 = _mm256_hadd_epi32(_mm256_hadd_epi32(a20, a21), _mm256_hadd_epi32(a22, a23));
            _mm_storeu_si128((__m128i *)s2, _mm_add_epi32(_mm256_castsi256_si128(h2), _mm256_extracti128_si256(h2, 1)));
            if (s2[0] > best_sc2) { best_sc2 = s2[0]; best_b2 = (uint16_t)(b + 0u); }
            if (s2[1] > best_sc2) { best_sc2 = s2[1]; best_b2 = (uint16_t)(b + 1u); }
            if (s2[2] > best_sc2) { best_sc2 = s2[2]; best_b2 = (uint16_t)(b + 2u); }
            if (s2[3] > best_sc2) { best_sc2 = s2[3]; best_b2 = (uint16_t)(b + 3u); }

            __m256i h3 = _mm256_hadd_epi32(_mm256_hadd_epi32(a30, a31), _mm256_hadd_epi32(a32, a33));
            _mm_storeu_si128((__m128i *)s3, _mm_add_epi32(_mm256_castsi256_si128(h3), _mm256_extracti128_si256(h3, 1)));
            if (s3[0] > best_sc3) { best_sc3 = s3[0]; best_b3 = (uint16_t)(b + 0u); }
            if (s3[1] > best_sc3) { best_sc3 = s3[1]; best_b3 = (uint16_t)(b + 1u); }
            if (s3[2] > best_sc3) { best_sc3 = s3[2]; best_b3 = (uint16_t)(b + 2u); }
            if (s3[3] > best_sc3) { best_sc3 = s3[3]; best_b3 = (uint16_t)(b + 3u); }
        }

        for (; b < n_buckets; b++) {
            const int16_t *cb = cent_i16_padded + b * dim_pad16;
            __m256i a0 = _mm256_setzero_si256(), a1 = _mm256_setzero_si256();
            __m256i a2 = _mm256_setzero_si256(), a3 = _mm256_setzero_si256();
            for (size_t k = 0u; k < dim_pad16; k += 16u) {
                __m256i vc = _mm256_loadu_si256((const __m256i *)(cb + k));
                a0 = _mm256_add_epi32(a0, _mm256_madd_epi16(_mm256_loadu_si256((const __m256i *)(r0_16 + k)), vc));
                a1 = _mm256_add_epi32(a1, _mm256_madd_epi16(_mm256_loadu_si256((const __m256i *)(r1_16 + k)), vc));
                a2 = _mm256_add_epi32(a2, _mm256_madd_epi16(_mm256_loadu_si256((const __m256i *)(r2_16 + k)), vc));
                a3 = _mm256_add_epi32(a3, _mm256_madd_epi16(_mm256_loadu_si256((const __m256i *)(r3_16 + k)), vc));
            }
            int32_t st4[4];
            __m256i ht = _mm256_hadd_epi32(_mm256_hadd_epi32(a0, a1), _mm256_hadd_epi32(a2, a3));
            _mm_storeu_si128((__m128i *)st4, _mm_add_epi32(_mm256_castsi256_si128(ht), _mm256_extracti128_si256(ht, 1)));
            if (st4[0] > best_sc0) { best_sc0 = st4[0]; best_b0 = (uint16_t)b; }
            if (st4[1] > best_sc1) { best_sc1 = st4[1]; best_b1 = (uint16_t)b; }
            if (st4[2] > best_sc2) { best_sc2 = st4[2]; best_b2 = (uint16_t)b; }
            if (st4[3] > best_sc3) { best_sc3 = st4[3]; best_b3 = (uint16_t)b; }
        }

        out_assign[r + 0u] = best_b0; out_bucket_counts[best_b0]++;
        out_assign[r + 1u] = best_b1; out_bucket_counts[best_b1]++;
        out_assign[r + 2u] = best_b2; out_bucket_counts[best_b2]++;
        out_assign[r + 3u] = best_b3; out_bucket_counts[best_b3]++;
    }

    for (; r < r_end; r++) {
        widen_i8_to_i16_padded_avx2(q_matrix_i8 + r * dim, r0_16, dim, dim_pad16);
        int32_t best_sc = INT32_MIN;
        uint16_t best_b = 0u;
        for (size_t b = 0u; b < n_buckets; b++) {
            const int16_t *cb = cent_i16_padded + b * dim_pad16;
            __m256i acc = _mm256_setzero_si256();
            for (size_t k = 0u; k < dim_pad16; k += 16u) {
                acc = _mm256_add_epi32(acc, _mm256_madd_epi16(
                    _mm256_loadu_si256((const __m256i *)(r0_16 + k)),
                    _mm256_loadu_si256((const __m256i *)(cb + k))
                ));
            }
            __m128i s4 = _mm_add_epi32(_mm256_castsi256_si128(acc), _mm256_extracti128_si256(acc, 1));
            s4 = _mm_hadd_epi32(s4, s4);
            s4 = _mm_hadd_epi32(s4, s4);
            int32_t sc = _mm_cvtsi128_si32(s4);
            if (sc > best_sc) { best_sc = sc; best_b = (uint16_t)b; }
        }
        out_assign[r] = best_b;
        out_bucket_counts[best_b]++;
    }

    if (r_buf != r_stack) {
        free(r_buf);
    }
}
#endif

typedef struct {
    const float *matrix_f32;
    const int8_t *q_matrix_i8;
    const float *row_norms_f32;
    const int64_t *ids_i64;
    const int16_t *cent_i16;
    const int8_t *cent_i8;
    size_t dim;
    size_t dim_pad16;
    size_t n_buckets;
    size_t r_start;
    size_t r_end;
    int use_avx2;
    uint16_t *assign;
    uint32_t *counts_or_cursors;
    float *out_matrix_f32;
    int8_t *out_q_i8;
    float *out_norms_f32;
    int64_t *out_ids_i64;
} MuseIvfWorkerSlice;

static void ivf_run_assign_worker(MuseIvfWorkerSlice *w) {
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    if (w->use_avx2) {
        ivf_assign_slice_i8_avx2(
            w->q_matrix_i8, w->r_start, w->r_end, w->dim,
            w->cent_i16, w->dim_pad16, w->n_buckets, w->assign, w->counts_or_cursors
        );
        return;
    }
#endif
    for (size_t r = w->r_start; r < w->r_end; r++) {
        const int8_t *rq = w->q_matrix_i8 + r * w->dim;
        int32_t best_sc = INT32_MIN;
        uint16_t best_b = 0u;
        for (size_t b = 0u; b < w->n_buckets; b++) {
            int32_t sc = dot_i8_fast(rq, w->cent_i8 + b * w->dim, w->dim);
            if (sc > best_sc) {
                best_sc = sc;
                best_b = (uint16_t)b;
            }
        }
        w->assign[r] = best_b;
        w->counts_or_cursors[best_b]++;
    }
}

static void ivf_run_scatter_worker(MuseIvfWorkerSlice *w) {
    const size_t row_f32_bytes = w->dim * sizeof(float);
    const size_t row_i8_bytes = w->dim * sizeof(int8_t);
    uint32_t *cur = w->counts_or_cursors;
    for (size_t r = w->r_start; r < w->r_end; r++) {
        uint16_t b = w->assign[r];
        size_t dst = (size_t)(cur[b]++);
        memcpy(w->out_matrix_f32 + dst * w->dim, w->matrix_f32 + r * w->dim, row_f32_bytes);
        memcpy(w->out_q_i8 + dst * w->dim, w->q_matrix_i8 + r * w->dim, row_i8_bytes);
        w->out_norms_f32[dst] = w->row_norms_f32[r];
        w->out_ids_i64[dst] = w->ids_i64[r];
    }
}

#if defined(_WIN32)
static DWORD WINAPI ivf_assign_thread_entry(LPVOID arg) {
    ivf_run_assign_worker((MuseIvfWorkerSlice *)arg);
    return 0;
}
static DWORD WINAPI ivf_scatter_thread_entry(LPVOID arg) {
    ivf_run_scatter_worker((MuseIvfWorkerSlice *)arg);
    return 0;
}
#else
static void *ivf_assign_thread_entry(void *arg) {
    ivf_run_assign_worker((MuseIvfWorkerSlice *)arg);
    return NULL;
}
static void *ivf_scatter_thread_entry(void *arg) {
    ivf_run_scatter_worker((MuseIvfWorkerSlice *)arg);
    return NULL;
}
#endif

static void ivf_dispatch_parallel_slices(MuseIvfWorkerSlice *slices, size_t n_workers, int is_scatter) {
    if (n_workers <= 1u) {
        if (is_scatter) ivf_run_scatter_worker(&slices[0]);
        else ivf_run_assign_worker(&slices[0]);
        return;
    }
#if defined(_WIN32)
    HANDLE handles[8];
    size_t spawned = 0u;
    for (size_t t = 1u; t < n_workers; t++) {
        HANDLE h = CreateThread(
            NULL, 0u,
            is_scatter ? ivf_scatter_thread_entry : ivf_assign_thread_entry,
            &slices[t], 0u, NULL
        );
        if (h != NULL) {
            handles[spawned++] = h;
        } else {
            if (is_scatter) ivf_run_scatter_worker(&slices[t]);
            else ivf_run_assign_worker(&slices[t]);
        }
    }
    if (is_scatter) ivf_run_scatter_worker(&slices[0]);
    else ivf_run_assign_worker(&slices[0]);
    if (spawned > 0u) {
        WaitForMultipleObjects((DWORD)spawned, handles, TRUE, INFINITE);
        for (size_t i = 0u; i < spawned; i++) CloseHandle(handles[i]);
    }
#else
    pthread_t tids[8];
    uint8_t ok[8];
    memset(ok, 0, sizeof(ok));
    for (size_t t = 1u; t < n_workers; t++) {
        if (pthread_create(&tids[t], NULL, is_scatter ? ivf_scatter_thread_entry : ivf_assign_thread_entry, &slices[t]) == 0) {
            ok[t] = 1u;
        } else {
            if (is_scatter) ivf_run_scatter_worker(&slices[t]);
            else ivf_run_assign_worker(&slices[t]);
        }
    }
    if (is_scatter) ivf_run_scatter_worker(&slices[0]);
    else ivf_run_assign_worker(&slices[0]);
    for (size_t t = 1u; t < n_workers; t++) {
        if (ok[t]) pthread_join(tids[t], NULL);
    }
#endif
}

MUSE_API size_t muse_fascon_ivf_train_and_partition_f32(
    const float *matrix_f32,
    const int8_t *q_matrix_i8,
    const float *row_norms_f32,
    const int64_t *ids_i64,
    size_t n_rows,
    size_t dim,
    size_t n_buckets,
    size_t kmeans_iters,
    float *out_matrix_f32,
    int8_t *out_q_i8,
    float *out_norms_f32,
    int64_t *out_ids_i64,
    float *out_centroids_f32,
    uint32_t *out_bucket_offsets
) {
    if (!matrix_f32 || !q_matrix_i8 || !row_norms_f32 || !ids_i64 ||
        !out_matrix_f32 || !out_q_i8 || !out_norms_f32 || !out_ids_i64 ||
        !out_centroids_f32 || !out_bucket_offsets ||
        n_rows == 0u || dim == 0u || n_buckets < 2u || n_buckets > 512u || n_buckets > n_rows) {
        return 0u;
    }

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    const int use_avx2 = muse_cpu_has_avx2();
#else
    const int use_avx2 = 0;
#endif

    /* 1. Deterministic strided unit-centroid initialization */
    const size_t step_seed = (n_rows / n_buckets > 0u) ? (n_rows / n_buckets) : 1u;
    for (size_t b = 0u; b < n_buckets; b++) {
        size_t sidx = (b * step_seed) % n_rows;
        float *dst_c = out_centroids_f32 + b * dim;
        memcpy(dst_c, matrix_f32 + sidx * dim, dim * sizeof(float));
        float rn = row_norms_f32[sidx];
        if (rn > 1e-12f) {
            vec_scale_f32_span(dst_c, 1.0f / rn, dim);
        } else {
            memset(dst_c, 0, dim * sizeof(float));
        }
    }

    /* 2. Native spherical K-Means training over stride-sampled training subset (zero stack memset) */
    size_t iters = kmeans_iters;
    if (iters < 1u) iters = 1u;
    if (iters > 16u) iters = 16u;

    size_t sample_cap = n_buckets * 32u;
    if (sample_cap < 2048u) sample_cap = 2048u;
    if (sample_cap > n_rows) sample_cap = n_rows;
    size_t sample_stride = n_rows / sample_cap;
    if (sample_stride == 0u) sample_stride = 1u;

    float *c_sums = (float *)malloc(n_buckets * dim * sizeof(float));
    if (!c_sums) {
        return 0u;
    }
    uint32_t c_counts[512];

    for (size_t it = 0u; it < iters; it++) {
        memset(c_sums, 0, n_buckets * dim * sizeof(float));
        memset(c_counts, 0, n_buckets * sizeof(uint32_t));

        for (size_t r = 0u; r < n_rows; r += sample_stride) {
            float rn = row_norms_f32[r];
            if (rn <= 1e-12f) continue;
            const float *vec = matrix_f32 + r * dim;
            float best_sc = -1e30f;
            size_t best_b = 0u;
            for (size_t b = 0u; b < n_buckets; b++) {
                float sc = dot_f32_no_memset(vec, out_centroids_f32 + b * dim, dim, use_avx2);
                if (sc > best_sc) {
                    best_sc = sc;
                    best_b = b;
                }
            }
            vec_axpy_f32_span(c_sums + best_b * dim, vec, 1.0f / rn, dim);
            c_counts[best_b]++;
        }

        for (size_t b = 0u; b < n_buckets; b++) {
            if (c_counts[b] > 0u) {
                float *cs = c_sums + b * dim;
                float cn = vec_norm_f32_span(cs, dim);
                if (cn > 1e-12f) {
                    vec_scale_f32_span(cs, 1.0f / cn, dim);
                    memcpy(out_centroids_f32 + b * dim, cs, dim * sizeof(float));
                }
            }
        }
    }
    free(c_sums);

    /* 3. Resource-bounded parallel 4x4 register-blocked quantized SIMD assignment (50k-500k scale) */
    const size_t dim_pad16 = (dim + 15u) & ~(size_t)15u;
    int16_t *cent_i16 = (int16_t *)calloc(n_buckets * dim_pad16, sizeof(int16_t));
    int8_t *cent_i8 = (int8_t *)calloc(n_buckets * dim, sizeof(int8_t));
    uint16_t *assign = (uint16_t *)malloc(n_rows * sizeof(uint16_t));
    if (!cent_i16 || !cent_i8 || !assign) {
        free(cent_i16);
        free(cent_i8);
        free(assign);
        return 0u;
    }

    for (size_t b = 0u; b < n_buckets; b++) {
        const float *cf = out_centroids_f32 + b * dim;
        int16_t *c16 = cent_i16 + b * dim_pad16;
        int8_t *c8 = cent_i8 + b * dim;
        for (size_t d = 0u; d < dim; d++) {
            int8_t qv = quantize_unit_scalar_i8(cf[d] * 127.0f);
            c8[d] = qv;
            c16[d] = (int16_t)qv;
        }
    }

    const size_t n_workers = muse_ivf_bounded_workers(n_rows);
    uint32_t worker_tables[8u * 512u];
    memset(worker_tables, 0, n_workers * 512u * sizeof(uint32_t));

    MuseIvfWorkerSlice slices[8];
    const size_t chunk = (n_rows + n_workers - 1u) / n_workers;
    size_t active_workers = 0u;
    for (size_t t = 0u; t < n_workers; t++) {
        size_t rs = t * chunk;
        if (rs >= n_rows) break;
        size_t re = rs + chunk;
        if (re > n_rows) re = n_rows;
        slices[active_workers].matrix_f32 = matrix_f32;
        slices[active_workers].q_matrix_i8 = q_matrix_i8;
        slices[active_workers].row_norms_f32 = row_norms_f32;
        slices[active_workers].ids_i64 = ids_i64;
        slices[active_workers].cent_i16 = cent_i16;
        slices[active_workers].cent_i8 = cent_i8;
        slices[active_workers].dim = dim;
        slices[active_workers].dim_pad16 = dim_pad16;
        slices[active_workers].n_buckets = n_buckets;
        slices[active_workers].r_start = rs;
        slices[active_workers].r_end = re;
        slices[active_workers].use_avx2 = use_avx2;
        slices[active_workers].assign = assign;
        slices[active_workers].counts_or_cursors = worker_tables + active_workers * 512u;
        slices[active_workers].out_matrix_f32 = out_matrix_f32;
        slices[active_workers].out_q_i8 = out_q_i8;
        slices[active_workers].out_norms_f32 = out_norms_f32;
        slices[active_workers].out_ids_i64 = out_ids_i64;
        active_workers++;
    }

    ivf_dispatch_parallel_slices(slices, active_workers, 0);
    free(cent_i16);
    free(cent_i8);

    /* 4. Lock-free 2D prefix-sum + parallel O(N) counting-sort scatter into bucket-contiguous arrays */
    uint32_t acc = 0u;
    for (size_t b = 0u; b < n_buckets; b++) {
        out_bucket_offsets[b] = acc;
        for (size_t t = 0u; t < active_workers; t++) {
            uint32_t cnt = worker_tables[t * 512u + b];
            worker_tables[t * 512u + b] = acc;
            acc += cnt;
        }
    }
    out_bucket_offsets[n_buckets] = acc;
    if ((size_t)acc != n_rows) {
        free(assign);
        return 0u;
    }

    ivf_dispatch_parallel_slices(slices, active_workers, 1);
    free(assign);
    return n_rows;
}
