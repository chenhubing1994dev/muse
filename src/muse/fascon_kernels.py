"""High-level Phase 2 & Phase 3 Fascon v1.0.0 Native Compute Kernels (ABI v10003-v10004).

Extracted from `fascon_core.py` to keep every Muse module clean, cohesive, and well below
the 1200-line modularization bound while preserving 100% backward-compatible re-exports.
"""
from __future__ import annotations

import ctypes
import hashlib
import math
import re
from typing import Any, Sequence

from .fascon_core import _JOBS_LOCK, _np, load_fascon_core_lib

_SIMHASH_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]")


def sidechain_duck_mix_fascon(
    voice: Sequence[float] | Any,
    bgm: Sequence[float] | Any,
    *,
    sample_rate: int = 24000,
    voice_gain: float = 1.0,
    base_gain: float = 0.24,
    duck_gain: float = 0.08,
    threshold: float = 0.06,
    attack_ms: float = 15.0,
    release_ms: float = 220.0,
    ceiling: float = 0.92,
) -> Any | None:
    """Native Fascon 0..4096 speech-driven BGM auto-ducking & soft-clip mixer."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_sidechain_duck_mix_f64"):
        return None
    v = _np.ascontiguousarray(_np.asarray(voice, dtype=_np.float64).reshape(-1))
    b = _np.ascontiguousarray(_np.asarray(bgm, dtype=_np.float64).reshape(-1))
    n = int(min(v.size, b.size))
    if n == 0:
        return _np.empty(0, dtype=_np.float64)
    sr = max(8000, int(sample_rate))
    atk_coeff = 1.0 - math.exp(-1.0 / max(1.0, (float(attack_ms) * 0.001) * sr))
    rel_coeff = 1.0 - math.exp(-1.0 / max(1.0, (float(release_ms) * 0.001) * sr))
    out = _np.empty(n, dtype=_np.float64)
    written = lib.muse_fascon_sidechain_duck_mix_f64(
        v.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        b.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        n,
        float(voice_gain),
        float(base_gain),
        float(duck_gain),
        float(threshold),
        float(atk_coeff),
        float(rel_coeff),
        float(ceiling),
        out.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
    )
    return out[: int(written)]


def audio_loudness_stats_fascon(
    samples: Sequence[float] | Any,
    *,
    target_rms_dbfs: float = -16.0,
    ceiling: float = 0.92,
) -> dict[str, float | int] | None:
    """Single-pass Fascon 0..4096 audio RMS/peak/DC/clip scanner with safe target-gain advice."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_audio_loudness_stats_f64"):
        return None
    arr = _np.ascontiguousarray(_np.asarray(samples, dtype=_np.float64).reshape(-1))
    if arr.size == 0:
        return None
    all_db = ctypes.c_double()
    act_db = ctypes.c_double()
    pk_abs = ctypes.c_double()
    pk_db = ctypes.c_double()
    dc = ctypes.c_double()
    act_ratio = ctypes.c_double()
    clip_cnt = ctypes.c_uint64()
    rec_gain = ctypes.c_double()
    rc = int(
        lib.muse_fascon_audio_loudness_stats_f64(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            int(arr.size),
            float(target_rms_dbfs),
            float(ceiling),
            ctypes.byref(all_db),
            ctypes.byref(act_db),
            ctypes.byref(pk_abs),
            ctypes.byref(pk_db),
            ctypes.byref(dc),
            ctypes.byref(act_ratio),
            ctypes.byref(clip_cnt),
            ctypes.byref(rec_gain),
        )
    )
    if rc != 0:
        return None
    return {
        "samples": int(arr.size),
        "all_rms_dbfs": float(all_db.value),
        "active_rms_dbfs": float(act_db.value),
        "peak_abs": float(pk_abs.value),
        "peak_dbfs": float(pk_db.value),
        "dc_offset": float(dc.value),
        "active_ratio": float(act_ratio.value),
        "clip_count": int(clip_cnt.value),
        "recommended_gain": float(rec_gain.value),
    }


def frame_luma_diagnostics_fascon(gray_u8: Any) -> dict[str, float] | None:
    """Single-pass Fascon uint8 grayscale diagnostics (mean, std, p05/p50/p95, shadow/highlight)."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_frame_luma_diagnostics_u8"):
        return None
    arr = _np.ascontiguousarray(_np.asarray(gray_u8, dtype=_np.uint8).reshape(-1))
    if arr.size == 0:
        return None
    mean_v = ctypes.c_double()
    std_v = ctypes.c_double()
    p05_v = ctypes.c_double()
    p50_v = ctypes.c_double()
    p95_v = ctypes.c_double()
    sh_v = ctypes.c_double()
    hi_v = ctypes.c_double()
    rc = int(
        lib.muse_fascon_frame_luma_diagnostics_u8(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            int(arr.size),
            ctypes.byref(mean_v),
            ctypes.byref(std_v),
            ctypes.byref(p05_v),
            ctypes.byref(p50_v),
            ctypes.byref(p95_v),
            ctypes.byref(sh_v),
            ctypes.byref(hi_v),
        )
    )
    if rc != 0:
        return None
    return {
        "mean_luma": float(mean_v.value),
        "contrast_stddev": float(std_v.value),
        "p05_luma": float(p05_v.value),
        "median_luma": float(p50_v.value),
        "p95_luma": float(p95_v.value),
        "shadow_fraction": float(sh_v.value),
        "highlight_fraction": float(hi_v.value),
    }


def laplacian_sharpness_var_fascon(gray_2d_u8: Any) -> float | None:
    """Zero-allocation integer 3x3 Laplacian variance matching `cv2.Laplacian(gray, CV_64F).var()`."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_laplacian_var_u8"):
        return None
    arr = _np.ascontiguousarray(_np.asarray(gray_2d_u8, dtype=_np.uint8))
    if arr.ndim != 2 or arr.shape[0] < 3 or arr.shape[1] < 3:
        return None
    var_v = ctypes.c_double()
    mean_v = ctypes.c_double()
    rc = int(
        lib.muse_fascon_laplacian_var_u8(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            int(arr.shape[0]),
            int(arr.shape[1]),
            ctypes.byref(var_v),
            ctypes.byref(mean_v),
        )
    )
    if rc != 0:
        return None
    return float(var_v.value)


def frame_diff_diagnostics_fascon(
    frame_a_u8: Any,
    frame_b_u8: Any,
    *,
    change_thresh: int = 24,
) -> dict[str, float] | None:
    """Single-pass Fascon 0..4096 frame-to-frame MAD, mean luma delta, and changed-pixel fraction."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_frame_diff_u8"):
        return None
    a = _np.ascontiguousarray(_np.asarray(frame_a_u8, dtype=_np.uint8).reshape(-1))
    b = _np.ascontiguousarray(_np.asarray(frame_b_u8, dtype=_np.uint8).reshape(-1))
    n = int(min(a.size, b.size))
    if n == 0:
        return None
    mad_v = ctypes.c_double()
    delta_v = ctypes.c_double()
    chg_v = ctypes.c_double()
    rc = int(
        lib.muse_fascon_frame_diff_u8(
            a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            b.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            n,
            max(0, min(255, int(change_thresh))),
            ctypes.byref(mad_v),
            ctypes.byref(delta_v),
            ctypes.byref(chg_v),
        )
    )
    if rc != 0:
        return None
    return {
        "mean_abs_diff": float(mad_v.value),
        "mean_luma_delta": float(delta_v.value),
        "changed_fraction": float(chg_v.value),
    }


def search_vectors_cosine_topk_fascon(
    query: Sequence[float] | Any,
    matrix: Sequence[Sequence[float]] | Any,
    *,
    top_k: int = 5,
) -> list[tuple[int, float]] | None:
    """Native Fascon #[fast_math] f32 cosine similarity Top-K retrieval."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_cosine_topk_f32"):
        return None
    q = _np.ascontiguousarray(_np.asarray(query, dtype=_np.float32).reshape(-1))
    m = _np.ascontiguousarray(_np.asarray(matrix, dtype=_np.float32))
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] != q.size:
        return []
    k = max(1, min(int(top_k), int(m.shape[0])))
    out_idx = _np.empty(k, dtype=_np.uint32)
    out_sc = _np.empty(k, dtype=_np.float32)
    cnt = int(
        lib.muse_fascon_cosine_topk_f32(
            q.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            m.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            int(m.shape[0]),
            int(m.shape[1]),
            k,
            out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        )
    )
    return [(int(out_idx[i]), float(out_sc[i])) for i in range(cnt)]


def rrf_hybrid_rerank_fascon(
    vec_scores: Sequence[float] | Any,
    lex_scores: Sequence[float] | Any,
    recency_scores: Sequence[float] | Any,
    ranks: Sequence[int] | Any | None = None,
    *,
    alpha: float = 0.55,
    beta: float = 0.30,
    gamma: float = 0.15,
    rrf_weight: float = 1.0,
    rrf_k: float = 60.0,
    top_k: int = 10,
) -> list[tuple[int, float]] | None:
    """Native Fascon #[fast_math] multi-signal RRF + weighted hybrid Top-K reranker."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_rrf_fuse_topk_f32"):
        return None
    v = _np.ascontiguousarray(_np.asarray(vec_scores, dtype=_np.float32).reshape(-1))
    l = _np.ascontiguousarray(_np.asarray(lex_scores, dtype=_np.float32).reshape(-1))
    r = _np.ascontiguousarray(_np.asarray(recency_scores, dtype=_np.float32).reshape(-1))
    n = int(min(v.size, l.size, r.size))
    if n == 0:
        return []
    if ranks is None:
        rk = _np.arange(1, n + 1, dtype=_np.uint32)
    else:
        rk = _np.ascontiguousarray(_np.asarray(ranks, dtype=_np.uint32).reshape(-1))[:n]
    k = max(1, min(int(top_k), n))
    out_idx = _np.empty(k, dtype=_np.uint32)
    out_sc = _np.empty(k, dtype=_np.float32)
    cnt = int(
        lib.muse_fascon_rrf_fuse_topk_f32(
            v.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            l.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            r.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            rk.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            n,
            float(alpha),
            float(beta),
            float(gamma),
            float(rrf_weight),
            max(1.0, float(rrf_k)),
            k,
            out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        )
    )
    return [(int(out_idx[i]), float(out_sc[i])) for i in range(cnt)]


def simhash64_text(text: str) -> int:
    """Compute a deterministic 64-bit SimHash fingerprint for English/CJK text."""
    raw = _SIMHASH_TOKEN_RE.findall(str(text or "").casefold())
    if not raw:
        return 0
    # Use bigrams for CJK characters and unigrams for Latin/digits for sharper near-dup sensitivity
    tokens: list[str] = []
    for idx, tok in enumerate(raw):
        tokens.append(tok)
        if idx + 1 < len(raw):
            tokens.append(tok + "|" + raw[idx + 1])
    acc = [0] * 64
    for tok in tokens:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "little")
        for bit in range(64):
            if (h >> bit) & 1:
                acc[bit] += 1
            else:
                acc[bit] -= 1
    fp = 0
    for bit in range(64):
        if acc[bit] > 0:
            fp |= 1 << bit
    return fp


def simhash_find_near_dups_fascon(
    fingerprints: Sequence[int] | Any,
    *,
    max_hamming: int = 8,
    max_pairs: int = 1024,
) -> list[tuple[int, int, int]] | None:
    """Native Fascon SWAR 64-bit popcount batch near-duplicate detector."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_simhash_near_dups_u64"):
        return None
    fps = _np.ascontiguousarray(_np.asarray(fingerprints, dtype=_np.uint64).reshape(-1))
    n = int(fps.size)
    if n < 2:
        return []
    cap = max(1, int(max_pairs))
    out_l = _np.empty(cap, dtype=_np.uint32)
    out_r = _np.empty(cap, dtype=_np.uint32)
    out_d = _np.empty(cap, dtype=_np.uint8)
    cnt = int(
        lib.muse_fascon_simhash_near_dups_u64(
            fps.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
            n,
            max(0, min(64, int(max_hamming))),
            out_l.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            out_r.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            out_d.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            cap,
        )
    )
    return [(int(out_l[i]), int(out_r[i]), int(out_d[i])) for i in range(cnt)]


def kg_bfs_distances_fascon(
    node_count: int,
    source_idx: int,
    edges: Sequence[tuple[int, int]] | None = None,
    *,
    edge_from_u32: Any | None = None,
    edge_to_u32: Any | None = None,
) -> dict[str, Any] | None:
    """Native Fascon O(1) bump_arena BFS shortest-hop traversal over <=256 KG nodes.

    Accepts either pre-packed zero-copy `uint32` NumPy arrays (`edge_from_u32`, `edge_to_u32`)
    or a Python `edges` sequence (fast-packed via NumPy when available).
    """
    lib = load_fascon_core_lib()
    if lib is None or not hasattr(lib, "muse_fascon_kg_bfs_distances"):
        return None
    nc = int(node_count)
    src = int(source_idx)
    if nc <= 0 or nc > 256 or src < 0 or src >= nc:
        return None

    if edge_from_u32 is not None and edge_to_u32 is not None and _np is not None:
        f_np = _np.ascontiguousarray(_np.asarray(edge_from_u32, dtype=_np.uint32).reshape(-1))
        t_np = _np.ascontiguousarray(_np.asarray(edge_to_u32, dtype=_np.uint32).reshape(-1))
        ec = int(min(f_np.size, t_np.size))
        if ec > 2048:
            return None
        from_ptr = f_np.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)) if ec > 0 else ctypes.POINTER(ctypes.c_uint32)()
        to_ptr = t_np.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)) if ec > 0 else ctypes.POINTER(ctypes.c_uint32)()
        dist_np = _np.empty(nc, dtype=_np.int32)
        with _JOBS_LOCK:
            reachable = int(
                lib.muse_fascon_kg_bfs_distances(
                    nc, src, from_ptr, to_ptr, ec, dist_np.ctypes.data_as(ctypes.POINTER(ctypes.c_int32))
                )
            )
        if reachable < 0:
            return None
        distances = dist_np.tolist()
    elif _np is not None:
        edge_list = edges or ()
        ec = len(edge_list)
        if ec > 2048:
            return None
        if ec > 0:
            arr = _np.asarray(edge_list, dtype=_np.uint32)
            f_np = _np.ascontiguousarray(arr[:, 0])
            t_np = _np.ascontiguousarray(arr[:, 1])
            from_ptr = f_np.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32))
            to_ptr = t_np.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32))
        else:
            from_ptr = ctypes.POINTER(ctypes.c_uint32)()
            to_ptr = ctypes.POINTER(ctypes.c_uint32)()
        dist_np = _np.empty(nc, dtype=_np.int32)
        with _JOBS_LOCK:
            reachable = int(
                lib.muse_fascon_kg_bfs_distances(
                    nc, src, from_ptr, to_ptr, ec, dist_np.ctypes.data_as(ctypes.POINTER(ctypes.c_int32))
                )
            )
        if reachable < 0:
            return None
        distances = dist_np.tolist()
    else:
        edge_list = edges or ()
        ec = len(edge_list)
        if ec > 2048:
            return None
        from_arr = (ctypes.c_uint32 * max(1, ec))()
        to_arr = (ctypes.c_uint32 * max(1, ec))()
        for idx, (u, v) in enumerate(edge_list):
            from_arr[idx] = int(u)
            to_arr[idx] = int(v)
        dist_arr = (ctypes.c_int32 * nc)()
        with _JOBS_LOCK:
            reachable = int(lib.muse_fascon_kg_bfs_distances(nc, src, from_arr, to_arr, ec, dist_arr))
        if reachable < 0:
            return None
        distances = [int(dist_arr[i]) for i in range(nc)]

    max_hops = max((d for d in distances if d >= 0), default=0)
    return {
        "node_count": nc,
        "source_idx": src,
        "edge_count": ec,
        "reachable_count": reachable,
        "max_hops": max_hops,
        "distances": distances,
    }
