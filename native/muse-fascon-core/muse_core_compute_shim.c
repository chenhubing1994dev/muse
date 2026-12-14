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
    return 10004u; /* Fascon 1.0.0 unified core v4 (Phase 3 Full Optimization) */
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
