/*
 * muse_core_plat.c — Shared Fascon v1.0.0 platform hooks + Windows CSPRNG
 * for the unified `muse_fascon_core.dll`.
 */

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#if defined(_WIN32)
#include <windows.h>
typedef BOOLEAN (WINAPI *RtlGenRandomFn)(PVOID, ULONG);
extern BOOLEAN WINAPI SystemFunction036(PVOID RandomBuffer, ULONG RandomBufferLength);
#else
#include <fcntl.h>
#include <unistd.h>
#endif

void fascon_plat_print(const char *s, size_t len) {
    (void)s;
    (void)len;
}

__attribute__((noreturn)) void fascon_plat_kernel_panic(uint32_t code, const char *msg) {
    fprintf(stderr, "MUSE-FASCON-CORE PANIC 0x%04x %s\n", (unsigned)code, msg ? msg : "");
    abort();
}

__attribute__((noreturn)) void fascon_plat_exit(int code) {
    exit(code);
}

__attribute__((noreturn)) void fascon_plat_halt(void) {
    abort();
}

uint32_t fascon_plat_cpu_id(void) {
    return 0u;
}

int fascon_plat_csprng_fill(uint8_t *buf, size_t len) {
    if (len == 0) {
        return 0;
    }
    if (!buf) {
        return -1;
    }
#if defined(_WIN32)
    size_t off = 0;
    while (off < len) {
        size_t chunk = len - off;
        if (chunk > 0x40000000u) {
            chunk = 0x40000000u;
        }
        if (!SystemFunction036(buf + off, (ULONG)chunk)) {
            return -1;
        }
        off += chunk;
    }
    return 0;
#elif defined(__APPLE__)
    arc4random_buf(buf, len);
    return 0;
#else
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd < 0) {
        return -1;
    }
    size_t off = 0;
    while (off < len) {
        ssize_t r = read(fd, buf + off, len - off);
        if (r <= 0) {
            close(fd);
            return -1;
        }
        off += (size_t)r;
    }
    close(fd);
    return 0;
#endif
}
