/*
 * muse_core_crypto_shim.c — C-ABI export bridge for `muse_pqc_crypto.fascon.c`
 * (FIPS 202 SHA3-256 / SHAKE256, RFC 8439 ChaCha20-Poly1305 AEAD, NIST FIPS 204 ML-DSA-65).
 *
 * `build.ps1` strips `#define FASCON2_RT_IMPLEMENTATION` from the staged copy of
 * `muse_pqc_crypto.fascon.c` so the Fascon runtime implementation is linked exactly once
 * from `muse_core_compute_shim.o`.
 */

#include <stddef.h>
#include <stdint.h>

#define fascon2_main muse_crypto_fascon2_main
#define fascon2_arena_regions muse_crypto_arena_regions
#define fascon2_arena_region_count muse_crypto_arena_region_count
#define fascon2_mmio_regions muse_crypto_mmio_regions
#define fascon2_mmio_region_count muse_crypto_mmio_region_count
#include "muse_pqc_crypto.decl.c"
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

static uint8_t g_empty_byte = 0u;

static inline f20_slice_t make_const_slice(const uint8_t *p, size_t n) {
    f20_slice_t s;
    s.p = (n > 0u && p != NULL) ? (uint8_t *)p : &g_empty_byte;
    s.n = (uint64_t)n;
    return s;
}

static inline f20_slice_t make_mut_slice(uint8_t *p, size_t n) {
    f20_slice_t s;
    s.p = (n > 0u && p != NULL) ? p : &g_empty_byte;
    s.n = (uint64_t)n;
    return s;
}

MUSE_API int32_t muse_fascon_sha3_256(const uint8_t *data, size_t len, uint8_t *out32) {
    if (!out32 || (len > 0u && !data)) {
        return -1;
    }
    f20_slice_t s = make_const_slice(data, len);
    fsc_crypto_sha3_256(&s, out32);
    return 0;
}

MUSE_API int32_t muse_fascon_shake256_32(const uint8_t *data, size_t len, uint8_t *out32) {
    if (!out32 || (len > 0u && !data)) {
        return -1;
    }
    f20_slice_t s = make_const_slice(data, len);
    fsc_crypto_shake256_32(&s, out32);
    return 0;
}

MUSE_API int32_t muse_fascon_random_bytes(uint8_t *out, size_t len) {
    if (len > 0u && !out) {
        return -1;
    }
    f20_slice_t s = make_mut_slice(out, len);
    return fsc_crypto_random_bytes(&s);
}

MUSE_API int32_t muse_fascon_chacha20_poly1305_seal(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *pt,
    size_t pt_len,
    uint8_t *ct,
    uint8_t *tag16
) {
    if (!key32 || !nonce12 || !tag16 || (aad_len > 0u && !aad) || (pt_len > 0u && (!pt || !ct))) {
        return -1;
    }
    f20_slice_t s_aad = make_const_slice(aad, aad_len);
    f20_slice_t s_pt = make_const_slice(pt, pt_len);
    f20_slice_t s_ct = make_mut_slice(ct, pt_len);
    return fsc_crypto_chacha_seal(key32, nonce12, &s_aad, &s_pt, &s_ct, tag16);
}

MUSE_API int32_t muse_fascon_chacha20_poly1305_open(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *ct,
    size_t ct_len,
    const uint8_t *tag16,
    uint8_t *pt
) {
    if (!key32 || !nonce12 || !tag16 || (aad_len > 0u && !aad) || (ct_len > 0u && (!ct || !pt))) {
        return -1;
    }
    f20_slice_t s_aad = make_const_slice(aad, aad_len);
    f20_slice_t s_ct = make_const_slice(ct, ct_len);
    f20_slice_t s_pt = make_mut_slice(pt, ct_len);
    return fsc_crypto_chacha_open(key32, nonce12, &s_aad, &s_ct, tag16, &s_pt);
}

MUSE_API int32_t muse_fascon_mldsa65_keygen(uint8_t *pk1952, uint8_t *sk4032) {
    if (!pk1952 || !sk4032) {
        return -1;
    }
    return fsc_crypto_mldsa65_keygen(pk1952, sk4032);
}

MUSE_API int32_t muse_fascon_mldsa65_sign(
    const uint8_t *sk4032,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    uint8_t *sig3309
) {
    if (!sk4032 || !sig3309 || ctx_len > 255u || (msg_len > 0u && !msg) || (ctx_len > 0u && !ctx)) {
        return -1;
    }
    f20_slice_t s_msg = make_const_slice(msg, msg_len);
    f20_slice_t s_ctx = make_const_slice(ctx, ctx_len);
    return fsc_crypto_mldsa65_sign(sk4032, &s_msg, &s_ctx, sig3309);
}

MUSE_API int32_t muse_fascon_mldsa65_verify(
    const uint8_t *pk1952,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    const uint8_t *sig3309
) {
    if (!pk1952 || !sig3309 || ctx_len > 255u || (msg_len > 0u && !msg) || (ctx_len > 0u && !ctx)) {
        return 0;
    }
    f20_slice_t s_msg = make_const_slice(msg, msg_len);
    f20_slice_t s_ctx = make_const_slice(ctx, ctx_len);
    return fsc_crypto_mldsa65_verify(pk1952, &s_msg, &s_ctx, sig3309);
}
