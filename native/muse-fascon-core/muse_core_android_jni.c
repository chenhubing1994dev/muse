/*
 * muse_core_android_jni.c — Android & HarmonyOS JNI bridge for `libmuse_fascon_core.so`
 *
 * Exposes the unified Fascon v1.0.0 Native Core (ABI v10006, 25 pillars: DSP, True-SoA
 * telemetry, seq scheduler, bump-arena DAG/IVF/BM25, RGB pixel engines, FIPS 202 SHA3-256,
 * RFC 8439 ChaCha20-Poly1305, NIST FIPS 204 ML-DSA-65) to `dev.muse.immortal.MainActivity` via standard JNI.
 */

#include <jni.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint32_t muse_fascon_core_abi_version(void);
extern int32_t muse_fascon_sha3_256(const uint8_t *data, size_t len, uint8_t *out32);
extern int32_t muse_fascon_random_bytes(uint8_t *out, size_t len);
extern int32_t muse_fascon_chacha20_poly1305_seal(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *pt,
    size_t pt_len,
    uint8_t *ct,
    uint8_t *tag16
);
extern int32_t muse_fascon_chacha20_poly1305_open(
    const uint8_t *key32,
    const uint8_t *nonce12,
    const uint8_t *aad,
    size_t aad_len,
    const uint8_t *ct,
    size_t ct_len,
    const uint8_t *tag16,
    uint8_t *pt
);
extern int32_t muse_fascon_mldsa65_keygen(uint8_t *pk1952, uint8_t *sk4032);
extern int32_t muse_fascon_mldsa65_sign(
    const uint8_t *sk4032,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    uint8_t *sig3309
);
extern int32_t muse_fascon_mldsa65_verify(
    const uint8_t *pk1952,
    const uint8_t *msg,
    size_t msg_len,
    const uint8_t *ctx,
    size_t ctx_len,
    const uint8_t *sig3309
);

static const char *muse_android_arch_name(void) {
#if defined(__aarch64__)
    return "arm64-v8a";
#elif defined(__arm__)
    return "armeabi-v7a";
#elif defined(__x86_64__)
    return "x86_64";
#elif defined(__i386__)
    return "x86";
#else
    return "unknown";
#endif
}

static void muse_bytes_to_hex(const uint8_t *src, size_t len, char *dst) {
    static const char kHex[] = "0123456789abcdef";
    for (size_t i = 0; i < len; ++i) {
        dst[i * 2u] = kHex[(src[i] >> 4u) & 0x0Fu];
        dst[i * 2u + 1u] = kHex[src[i] & 0x0Fu];
    }
    dst[len * 2u] = '\0';
}

JNIEXPORT jint JNICALL
Java_dev_muse_immortal_MainActivity_nativeFasconAbiVersion(JNIEnv *env, jclass clazz) {
    (void)env;
    (void)clazz;
    return (jint)muse_fascon_core_abi_version();
}

JNIEXPORT jstring JNICALL
Java_dev_muse_immortal_MainActivity_nativeFasconSha3Hex(
    JNIEnv *env,
    jclass clazz,
    jbyteArray input
) {
    (void)clazz;
    if (input == NULL) {
        return (*env)->NewStringUTF(env, "");
    }
    jsize len = (*env)->GetArrayLength(env, input);
    jbyte *bytes = (len > 0) ? (*env)->GetByteArrayElements(env, input, NULL) : NULL;
    uint8_t digest[32];
    memset(digest, 0, sizeof(digest));
    int32_t rc = muse_fascon_sha3_256(
        (const uint8_t *)bytes,
        (len > 0) ? (size_t)len : 0u,
        digest
    );
    if (bytes != NULL) {
        (*env)->ReleaseByteArrayElements(env, input, bytes, JNI_ABORT);
    }
    if (rc != 0) {
        return (*env)->NewStringUTF(env, "");
    }
    char hex[65];
    muse_bytes_to_hex(digest, sizeof(digest), hex);
    return (*env)->NewStringUTF(env, hex);
}

JNIEXPORT jstring JNICALL
Java_dev_muse_immortal_MainActivity_nativeFasconSelfTestJson(JNIEnv *env, jclass clazz) {
    (void)clazz;
    uint32_t abi = muse_fascon_core_abi_version();

    /* 1. FIPS 202 SHA3-256 check */
    const uint8_t probe[] = "muse-fascon-android";
    uint8_t digest[32];
    memset(digest, 0, sizeof(digest));
    int sha3_ok = (muse_fascon_sha3_256(probe, sizeof(probe) - 1u, digest) == 0);
    if (sha3_ok) {
        int nonzero = 0;
        for (size_t i = 0; i < sizeof(digest); ++i) {
            if (digest[i] != 0u) {
                nonzero = 1;
                break;
            }
        }
        sha3_ok = nonzero;
    }

    /* 2. RFC 8439 ChaCha20-Poly1305 AEAD seal/open check */
    uint8_t key[32];
    uint8_t nonce[12];
    const uint8_t aad[] = "muse-android-aad";
    const uint8_t pt[] = "muse-pqc-vault-ok";
    uint8_t ct[sizeof(pt)];
    uint8_t dec[sizeof(pt)];
    uint8_t tag[16];
    int chacha_ok = 0;
    if (muse_fascon_random_bytes(key, sizeof(key)) == 0 &&
        muse_fascon_random_bytes(nonce, sizeof(nonce)) == 0) {
        if (muse_fascon_chacha20_poly1305_seal(
                key, nonce, aad, sizeof(aad) - 1u, pt, sizeof(pt) - 1u, ct, tag) == 0 &&
            muse_fascon_chacha20_poly1305_open(
                key, nonce, aad, sizeof(aad) - 1u, ct, sizeof(pt) - 1u, tag, dec) == 0 &&
            memcmp(pt, dec, sizeof(pt) - 1u) == 0) {
            chacha_ok = 1;
        }
    }

    /* 3. NIST FIPS 204 ML-DSA-65 keygen/sign/verify check (heap buffers for JNI stack safety) */
    int mldsa65_ok = 0;
    uint8_t *pk = (uint8_t *)calloc(1u, 1952u);
    uint8_t *sk = (uint8_t *)calloc(1u, 4032u);
    uint8_t *sig = (uint8_t *)calloc(1u, 3309u);
    if (pk != NULL && sk != NULL && sig != NULL) {
        const uint8_t ctx[] = "muse-android";
        if (muse_fascon_mldsa65_keygen(pk, sk) == 0 &&
            muse_fascon_mldsa65_sign(sk, probe, sizeof(probe) - 1u, ctx, sizeof(ctx) - 1u, sig) == 0 &&
            muse_fascon_mldsa65_verify(pk, probe, sizeof(probe) - 1u, ctx, sizeof(ctx) - 1u, sig) == 1) {
            mldsa65_ok = 1;
        }
    }
    if (sk != NULL) {
        memset(sk, 0, 4032u);
        free(sk);
    }
    free(pk);
    free(sig);

    int all_ok = (abi >= 10006u) && sha3_ok && chacha_ok && mldsa65_ok;
    char out[256];
    snprintf(
        out,
        sizeof(out),
        "{\"ok\":%s,\"abi\":%u,\"arch\":\"%s\",\"pillars\":25,\"sha3_ok\":%s,\"chacha_ok\":%s,\"mldsa65_ok\":%s}",
        all_ok ? "true" : "false",
        (unsigned)abi,
        muse_android_arch_name(),
        sha3_ok ? "true" : "false",
        chacha_ok ? "true" : "false",
        mldsa65_ok ? "true" : "false"
    );
    return (*env)->NewStringUTF(env, out);
}
