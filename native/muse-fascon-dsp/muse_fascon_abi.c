/*
 * muse_fascon_abi.c — Minimal Windows/POSIX C-ABI DLL bridge for Muse's
 * Fascon v1.0.0 DSP & Frame-Telemetry kernels (`muse_dsp.fascon.c`).
 *
 * Every DSP sample loop and True-SoA arena reduction runs inside the
 * Fascon-generated `fsc_*` functions. This shim only exports C-ABI symbols
 * for Python `ctypes` and feeds caller pointers in zero-copy 4096-sample blocks.
 */

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "muse_dsp.fascon.c"

#if defined(_WIN32)
#define MUSE_API __declspec(dllexport)
#else
#define MUSE_API __attribute__((visibility("default")))
#endif

/* ───── Fascon v1.0.0 required platform hooks ───── */
void fascon_plat_print(const char *s, size_t len) {
    (void)s;
    (void)len;
}
FASCON_NORETURN void fascon_plat_kernel_panic(uint32_t code, const char *msg) {
    fprintf(stderr, "MUSE-FASCON PANIC 0x%04x %s\n", (unsigned)code, msg ? msg : "");
    abort();
}
FASCON_NORETURN void fascon_plat_exit(int code) {
    exit(code);
}
FASCON_NORETURN void fascon_plat_halt(void) {
    abort();
}
uint32_t fascon_plat_cpu_id(void) {
    return 0u;
}

static inline size_t round_ties_even_to_size(double v) {
    double r = fsc_round_ties_even_f64(v);
    return r > 0.0 ? (size_t)r : 0u;
}

/* ───── Kernel 1: Biquad IIR Filter (calls fsc_biquad_block_4096 / _tail) ───── */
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

/* ───── Kernel 2: EBU R128 / ITU-R BS.1770-4 Integrated LUFS (Fascon biquad + sum_sq) ───── */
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

/* ───── Kernel 3: Stereo Equal-Power Panning (calls fsc_stereo_pan_block_4096) ───── */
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

/* ───── Kernel 4: Audio RMS Window Energy Mask (calls fsc_energy_sum_i16_*) ───── */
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

/* ───── Kernel 5: Trim & Normalize PCM16 (f32 / f64 via fsc_peak_abs_* + fsc_scale_encode_*) ───── */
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

/* ───── Kernel 6: Adaptive Scene Cut Detection (calls fsc_scene_cuts_chunk) ───── */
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
    if (!scores_ptr || !out_frames || !out_scores || !out_ratios || n == 0 || out_cap == 0) {
        return 0;
    }
    size_t w = (window_width < 1) ? 1u : (size_t)window_width;
    int64_t gap = (min_gap_frames < 1) ? 1 : (int64_t)min_gap_frames;
    /* Chunk buffer holds 4096 core + up to 64 halo on each side = 4224 */
    size_t core = (w <= 64u) ? 4096u : (w < 2000u ? (4224u - 2u * w) : 0u);
    if (core == 0) {
        return 0;
    }

    fsc_CutScanState st = {-gap};
    size_t total_cuts = 0;
    double chunk_buf[4224];
    int32_t tmp_frames[4096];
    double tmp_scores[4096];
    double tmp_ratios[4096];

    for (size_t start = 0; start < n; start += core) {
        size_t end = (start + core < n) ? (start + core) : n;
        size_t lo = (start > w) ? (start - w) : 0u;
        size_t hi = (end + w < n) ? (end + w) : n;
        size_t vlen = hi - lo;
        memcpy(chunk_buf, scores_ptr + lo, vlen * sizeof(double));
        size_t found = fsc_scene_cuts_chunk(
            chunk_buf,
            vlen,
            start - lo,
            end - lo,
            (int64_t)lo,
            adaptive_ratio,
            min_content_val,
            w,
            gap,
            &st,
            tmp_frames,
            tmp_scores,
            tmp_ratios
        );
        for (size_t k = 0; k < found && total_cuts < out_cap; k++) {
            out_frames[total_cuts] = tmp_frames[k];
            out_scores[total_cuts] = tmp_scores[k];
            out_ratios[total_cuts] = tmp_ratios[k];
            total_cuts++;
        }
    }
    return total_cuts;
}

/* ───── Kernel 7: Fascon Signature True-SoA #[fast_math] Frame Telemetry Arena ───── */
MUSE_API uint64_t muse_fascon_frames_load(
    const double *rms,
    const double *motion,
    const float *pitch,
    const uint32_t *flags,
    size_t n
) {
    fsc_frames_clear();
    if (!rms || !motion || !pitch || !flags || n == 0) {
        return 0u;
    }
    uint64_t loaded = 0u;
    size_t lim = (n > 65536u) ? 65536u : n;
    for (size_t i = 0; i < lim; i++) {
        loaded += (uint64_t)fsc_frames_push(rms[i], motion[i], pitch[i], flags[i]);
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

MUSE_API double muse_fascon_frames_peak_motion(void) {
    return fsc_frames_peak_motion();
}

MUSE_API void muse_fascon_frames_boost_speech_energy(double delta) {
    fsc_frames_boost_speech_energy(delta);
}

MUSE_API void muse_fascon_frames_reset_cut_motion(double val) {
    fsc_frames_reset_cut_motion(val);
}
