"""Phase 5 Hyper-Scale & Fused Pixel/Lexical Fascon v1.0.0 Native Kernels (ABI v10006, Pillars 20-25).

Pillars 20-25:
  20. `vector_ivf_int8_topk`: Symmetric `int8` L2-quantized vector pre-filter + coarse IVF buckets +
      O(1) `bump_arena @vec_rerank_scratch` exact `f32` cosine Top-K engine (50k-500k memories).
  21. `rgb_visual_signature_u8`: Single-pass RGB mean/std + BT.601 luma/contrast + HSV saturation +
      48-bin color histogram kernel (zero intermediate Pillow `L`/`HSV` image allocations).
  22. `rgb_canvas_backdrop_scrim_u8`: Single-pass division-free RGB vertical scrim alpha compositor &
      zero-heap-explosion 2D elliptical radial-glow + vertical-gradient RGB backdrop renderer.
  23. `utf8_simhash_bm25_topk`: Single-pass zero-allocation UTF-8 tokenizer (ASCII + CJK unigram/bigram),
      batch 64-bit SplitMix64 SimHash fingerprinter, and `bump_arena @bm25_scratch` Okapi BM25 scorer.
  24. `podcast_prosody_synth_i16`: Fused single-pass coupled-phasor + polynomial Chebyshev FM prosody
      dual-persona podcast episode stereo PCM16 synthesizer (zero per-sample `libm` calls).
  25. `jsonl_tail_index_u8`: Zero-bounds-check `0..4096` fast JSONL record counter & reverse-tail
      byte-offset scanner with `(mtime_ns, size)` thread-safe tail cache.
"""
from __future__ import annotations

from collections import OrderedDict
import ctypes
import json
import math
from pathlib import Path
import re
import statistics
import threading
import time
from typing import Any, Callable, Sequence

from .fascon_core import _np, load_fascon_core_lib

_VEC_RERANK_LOCK = threading.Lock()
_BM25_ARENA_LOCK = threading.Lock()
_JSONL_CACHE_LOCK = threading.Lock()
_JSONL_TAIL_CACHE: "OrderedDict[str, tuple[int, int, int, list[dict[str, Any]]]]" = OrderedDict()
_JSONL_CACHE_MAX_FILES = 128

_PY_WORD_OR_CJK_RE = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]+")
_MASK64 = 0xFFFFFFFFFFFFFFFF


def bind_phase5_kernels(lib: ctypes.CDLL) -> None:
    """Register ctypes argtypes/restypes for Phase 5 ABI v10006 exports (Pillars 20-25)."""
    pf32 = ctypes.POINTER(ctypes.c_float)
    pf64 = ctypes.POINTER(ctypes.c_double)
    pi8 = ctypes.POINTER(ctypes.c_int8)
    pu8 = ctypes.POINTER(ctypes.c_uint8)
    pi16 = ctypes.POINTER(ctypes.c_int16)
    pi32 = ctypes.POINTER(ctypes.c_int32)
    pi64 = ctypes.POINTER(ctypes.c_int64)
    pu32 = ctypes.POINTER(ctypes.c_uint32)
    pu64 = ctypes.POINTER(ctypes.c_uint64)
    sz = ctypes.c_size_t
    specs: tuple[tuple[str, list[Any], Any], ...] = (
        ("muse_fascon_quantize_rows_i8", [pf32, sz, sz, pi8, pf32], sz),
        ("muse_fascon_ivf_int8_topk_f32", [pf32, pi8, pf32, pf32, sz, sz, pu32, sz, sz, sz, pu32, pf32], sz),
        ("muse_fascon_ivf_buckets_topk_f32", [pf32, pi8, pf32, pf32, sz, sz, pf32, pu32, sz, sz, sz, sz, pu32, pf32], sz),
        ("muse_fascon_ivf_train_and_partition_f32", [pf32, pi8, pf32, pi64, sz, sz, sz, sz, pf32, pi8, pf32, pi64, pf32, pu32], sz),
        ("muse_fascon_rgb_visual_signature_u8", [pu8, sz, pf64, pf64, pf64, pf64, pf64, pf64], ctypes.c_int),
        ("muse_fascon_rgb_visual_signature_strided_u8", [pu8, sz, sz, pf64, pf64, pf64, pf64, pf64, pf64], ctypes.c_int),
        ("muse_fascon_scrim_blend_rgb_u8", [pu8, sz, sz, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, pu8, pu8], ctypes.c_int),
        ("muse_fascon_scrim_blend_rgb_to_rgbx_u8", [pu8, sz, sz, sz, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, pu8, pu8], ctypes.c_int),
        ("muse_fascon_render_radial_backdrop_rgb_u8", [sz, sz, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, pi32, pi32, pi32, pu8], ctypes.c_int),
        ("muse_fascon_simhash64_utf8_batch", [pu8, pu32, sz, pu64], sz),
        ("muse_fascon_tokenize_query_hashes_utf8", [pu8, sz, pu64, sz], sz),
        ("muse_fascon_bm25_utf8_topk_f32", [pu8, pu32, sz, pu64, sz, ctypes.c_float, ctypes.c_float, sz, pu32, pf32, pf32], sz),
        ("muse_fascon_bm25_utf8_query_topk_f32", [pu8, pu32, sz, pu8, sz, ctypes.c_float, ctypes.c_float, sz, pu32, pf32, pf32], sz),
        ("muse_fascon_bm25_csr_build_u8", [pu8, pu32, sz, pu8, sz], sz),
        ("muse_fascon_bm25_csr_topk_f32", [pu8, sz, pu8, sz, ctypes.c_float, ctypes.c_float, sz, pu32, pf32, pf32], sz),
        ("muse_fascon_synth_podcast_episode_i16", [ctypes.c_int, ctypes.c_double, ctypes.c_double, pu8, pu32, sz, sz, pi16, sz], sz),
        ("muse_fascon_jsonl_tail_scan_u8", [pu8, sz, sz, pu32, pu32, pu64], sz),
    )
    for sym, argtypes, restype in specs:
        fn = getattr(lib, sym, None)
        if fn is not None:
            fn.argtypes = argtypes
            fn.restype = restype


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 20: Symmetric int8 Vector Quantization + IVF Bucket + bump_arena Top-K
# ─────────────────────────────────────────────────────────────────────────────

def quantize_vectors_i8_fascon(matrix_f32: Any) -> tuple[Any, Any] | None:
    """Batch-quantize `(N, D)` float32 rows to L2-normalized symmetric `int8` + `float32` norms."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_quantize_rows_i8"):
        return None
    mat = _np.ascontiguousarray(_np.asarray(matrix_f32, dtype=_np.float32))
    if mat.ndim != 2 or mat.shape[0] == 0 or mat.shape[1] == 0:
        return None
    n_rows, dim = int(mat.shape[0]), int(mat.shape[1])
    q_i8 = _np.empty((n_rows, dim), dtype=_np.int8)
    norms = _np.empty(n_rows, dtype=_np.float32)
    done = int(
        lib.muse_fascon_quantize_rows_i8(
            mat.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            n_rows,
            dim,
            q_i8.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),
            norms.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        )
    )
    if done != n_rows:
        return None
    return q_i8, norms


def ivf_int8_topk_fascon(
    query_f32: Sequence[float] | Any,
    q_matrix_i8: Any,
    matrix_f32: Any,
    row_norms_f32: Any,
    *,
    candidate_rows_u32: Any | None = None,
    rerank_m: int = 64,
    top_k: int = 10,
) -> list[tuple[int, float]] | None:
    """Two-stage `int8` dot-product pre-filter + O(1) `bump_arena` exact `f32` cosine Top-K."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_ivf_int8_topk_f32"):
        return None
    q = (
        query_f32
        if isinstance(query_f32, _np.ndarray) and query_f32.dtype == _np.float32 and query_f32.ndim == 1 and query_f32.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(query_f32, dtype=_np.float32).reshape(-1))
    )
    qm = (
        q_matrix_i8
        if isinstance(q_matrix_i8, _np.ndarray) and q_matrix_i8.dtype == _np.int8 and q_matrix_i8.ndim == 2 and q_matrix_i8.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(q_matrix_i8, dtype=_np.int8))
    )
    mf = (
        matrix_f32
        if isinstance(matrix_f32, _np.ndarray) and matrix_f32.dtype == _np.float32 and matrix_f32.ndim == 2 and matrix_f32.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(matrix_f32, dtype=_np.float32))
    )
    rn = (
        row_norms_f32
        if isinstance(row_norms_f32, _np.ndarray) and row_norms_f32.dtype == _np.float32 and row_norms_f32.ndim == 1 and row_norms_f32.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(row_norms_f32, dtype=_np.float32).reshape(-1))
    )
    if qm.ndim != 2 or mf.ndim != 2 or qm.shape != mf.shape:
        return None
    n_rows, dim = int(mf.shape[0]), int(mf.shape[1])
    if n_rows == 0 or dim == 0 or q.size != dim or rn.size != n_rows:
        return []
    k = max(1, min(256, int(top_k), n_rows))
    m_cap = max(k, min(256, int(rerank_m)))

    cand_arr = None
    if candidate_rows_u32 is not None:
        cand_arr = _np.ascontiguousarray(_np.asarray(candidate_rows_u32, dtype=_np.uint32).reshape(-1))
        if cand_arr.size == 0:
            return []
        cand_ptr = cand_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32))
        n_cand = int(cand_arr.size)
    else:
        cand_ptr = ctypes.POINTER(ctypes.c_uint32)()
        n_cand = 0

    out_idx = _np.empty(k, dtype=_np.uint32)
    out_sc = _np.empty(k, dtype=_np.float32)
    with _VEC_RERANK_LOCK:
        got = int(
            lib.muse_fascon_ivf_int8_topk_f32(
                q.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                qm.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),
                mf.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                rn.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                n_rows,
                dim,
                cand_ptr,
                n_cand,
                m_cap,
                k,
                out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            )
        )
    return [(int(out_idx[i]), float(out_sc[i])) for i in range(got)]


def ivf_train_and_partition_fascon(
    matrix_f32: Any,
    ids: Sequence[int] | Any | None = None,
    *,
    q_matrix_i8: Any | None = None,
    row_norms_f32: Any | None = None,
    n_buckets: int = 32,
    kmeans_iters: int = 4,
) -> dict[str, Any] | None:
    """Pillar 20d/28: 50k-500k scale native Fascon spherical K-Means + SIMD assignment + O(N) counting-sort partition."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_ivf_train_and_partition_f32"):
        return None
    mat = (
        matrix_f32
        if isinstance(matrix_f32, _np.ndarray) and matrix_f32.dtype == _np.float32 and matrix_f32.ndim == 2 and matrix_f32.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(matrix_f32, dtype=_np.float32))
    )
    if mat.ndim != 2 or mat.shape[0] == 0 or mat.shape[1] == 0:
        return None
    n_rows, dim = int(mat.shape[0]), int(mat.shape[1])
    b_cnt = int(n_buckets)
    if b_cnt < 2 or b_cnt > 512 or b_cnt > n_rows:
        return None

    if ids is None:
        id_arr = _np.arange(n_rows, dtype=_np.int64)
    else:
        id_arr = (
            ids
            if isinstance(ids, _np.ndarray) and ids.dtype == _np.int64 and ids.ndim == 1 and ids.flags.c_contiguous
            else _np.ascontiguousarray(_np.asarray(ids, dtype=_np.int64).reshape(-1))
        )
        if int(id_arr.size) != n_rows:
            return None

    if q_matrix_i8 is not None and row_norms_f32 is not None:
        qm = _np.ascontiguousarray(_np.asarray(q_matrix_i8, dtype=_np.int8))
        rn = _np.ascontiguousarray(_np.asarray(row_norms_f32, dtype=_np.float32).reshape(-1))
    else:
        q_res = quantize_vectors_i8_fascon(mat)
        if q_res is None:
            return None
        qm, rn = q_res

    out_mat = _np.empty_like(mat)
    out_q = _np.empty_like(qm)
    out_rn = _np.empty_like(rn)
    out_ids = _np.empty_like(id_arr)
    out_centroids = _np.empty((b_cnt, dim), dtype=_np.float32)
    out_offsets = _np.empty(b_cnt + 1, dtype=_np.uint32)

    done = int(
        lib.muse_fascon_ivf_train_and_partition_f32(
            mat.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            qm.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),
            rn.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            id_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            n_rows,
            dim,
            b_cnt,
            max(1, min(16, int(kmeans_iters))),
            out_mat.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            out_q.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),
            out_rn.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            out_ids.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            out_centroids.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            out_offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
        )
    )
    if done != n_rows:
        return None
    return {
        "matrix_f32": out_mat,
        "q_matrix_i8": out_q,
        "row_norms_f32": out_rn,
        "ids": out_ids,
        "centroids_f32": out_centroids,
        "bucket_offsets_u32": out_offsets,
        "n_buckets": b_cnt,
    }


class FasconQuantizedVectorIndex:
    """50k-500k scale L2-normalized `int8` + optional coarse IVF bucket vector index with exact `f32` rerank.

    Provides 100% transparent NumPy/pure-Python fallback when `muse_fascon_core` is disabled.
    """

    def __init__(
        self,
        vectors: Any,
        ids: Sequence[int] | Any | None = None,
        *,
        n_buckets: int | None = None,
        ivf_min_rows: int = 4096,
        kmeans_iters: int = 4,
    ) -> None:
        if _np is None:
            raise RuntimeError("NumPy is required for FasconQuantizedVectorIndex")
        mat = _np.ascontiguousarray(_np.asarray(vectors, dtype=_np.float32))
        if mat.ndim != 2 or mat.shape[0] == 0 or mat.shape[1] == 0:
            raise ValueError("vectors must be a non-empty 2D float32 array")
        self.matrix_f32 = mat
        self.n_rows, self.dim = int(mat.shape[0]), int(mat.shape[1])
        if ids is None:
            self.ids = _np.arange(self.n_rows, dtype=_np.int64)
        else:
            id_arr = _np.ascontiguousarray(_np.asarray(ids, dtype=_np.int64).reshape(-1))
            if int(id_arr.size) != self.n_rows:
                raise ValueError("ids length must match vectors row count")
            self.ids = id_arr

        q_res = quantize_vectors_i8_fascon(mat)
        if q_res is not None:
            self.q_matrix_i8, self.row_norms_f32 = q_res
            self.native_quantized = True
        else:
            norms = _np.linalg.norm(mat, axis=1).astype(_np.float32)
            safe_norms = _np.where(norms > 1e-12, norms, 1.0).astype(_np.float32)
            scaled = _np.clip(_np.rint(mat * (127.0 / safe_norms[:, None])), -127, 127).astype(_np.int8)
            scaled[norms <= 1e-12] = 0
            self.q_matrix_i8 = _np.ascontiguousarray(scaled)
            self.row_norms_f32 = _np.ascontiguousarray(norms)
            self.native_quantized = False

        self.centroids_f32: Any | None = None
        self.bucket_offsets_u32: Any | None = None
        self._bucket_rows_cache: list[Any] | None = None
        self.n_buckets = 0
        self.native_ivf_clustered = False
        if self.n_rows >= max(64, int(ivf_min_rows)):
            b_cnt = int(n_buckets) if n_buckets is not None else min(128, max(16, int(round(math.sqrt(self.n_rows) / 4.0)) * 4))
            b_cnt = max(2, min(b_cnt, self.n_rows // 16))
            if b_cnt >= 2:
                self._build_ivf_buckets(b_cnt, max(1, min(16, int(kmeans_iters))))

    @property
    def bucket_rows(self) -> list[Any] | None:
        if self._bucket_rows_cache is not None:
            return self._bucket_rows_cache
        if self.bucket_offsets_u32 is None or _np is None or self.n_buckets <= 0:
            return None
        cuts = self.bucket_offsets_u32
        self._bucket_rows_cache = [
            _np.arange(int(cuts[b]), int(cuts[b + 1]), dtype=_np.uint32)
            for b in range(self.n_buckets)
        ]
        return self._bucket_rows_cache

    @bucket_rows.setter
    def bucket_rows(self, value: list[Any] | None) -> None:
        self._bucket_rows_cache = value

    def _build_ivf_buckets(self, n_buckets: int, iters: int) -> None:
        assert _np is not None
        native_part = ivf_train_and_partition_fascon(
            self.matrix_f32,
            self.ids,
            q_matrix_i8=self.q_matrix_i8,
            row_norms_f32=self.row_norms_f32,
            n_buckets=n_buckets,
            kmeans_iters=iters,
        )
        if native_part is not None:
            self.matrix_f32 = native_part["matrix_f32"]
            self.q_matrix_i8 = native_part["q_matrix_i8"]
            self.row_norms_f32 = native_part["row_norms_f32"]
            self.ids = native_part["ids"]
            self.centroids_f32 = native_part["centroids_f32"]
            self.bucket_offsets_u32 = native_part["bucket_offsets_u32"]
            self._bucket_rows_cache = None
            self.n_buckets = n_buckets
            self.native_ivf_clustered = True
            return

        step_seed = max(1, self.n_rows // n_buckets)
        seed_idx = (_np.arange(n_buckets, dtype=_np.int64) * step_seed) % self.n_rows
        safe_norms = _np.where(self.row_norms_f32 > 1e-12, self.row_norms_f32, 1.0)
        centroids = (self.matrix_f32[seed_idx] / safe_norms[seed_idx, None]).astype(_np.float32)

        sample_cap = min(self.n_rows, max(n_buckets * 32, 2048))
        sample_stride = max(1, self.n_rows // sample_cap)
        sample_mat = self.matrix_f32[::sample_stride]
        sample_norms = safe_norms[::sample_stride, None]
        unit_sample = (sample_mat / sample_norms).astype(_np.float32)

        for _ in range(iters):
            assign = _np.argmax(unit_sample @ centroids.T, axis=1)
            for b in range(n_buckets):
                mask = assign == b
                if _np.any(mask):
                    c = unit_sample[mask].mean(axis=0)
                    cn = float(_np.linalg.norm(c))
                    if cn > 1e-12:
                        centroids[b] = c / cn

        full_assign = _np.empty(self.n_rows, dtype=_np.int32)
        centroids_t = _np.ascontiguousarray(centroids.T)
        chunk = 16384
        for start in range(0, self.n_rows, chunk):
            end = min(self.n_rows, start + chunk)
            scores = self.matrix_f32[start:end] @ centroids_t
            full_assign[start:end] = _np.argmax(scores, axis=1)

        # Permute vectors, quantized int8 rows, norms, and ids into bucket-contiguous order
        # so multi-bucket IVF probing streams sequential DRAM spans with zero np.concatenate!
        order = _np.argsort(full_assign, kind="mergesort")
        sorted_b = full_assign[order]
        cuts = _np.searchsorted(sorted_b, _np.arange(n_buckets + 1, dtype=_np.int32)).astype(_np.uint32)
        self.matrix_f32 = _np.ascontiguousarray(self.matrix_f32[order])
        self.q_matrix_i8 = _np.ascontiguousarray(self.q_matrix_i8[order])
        self.row_norms_f32 = _np.ascontiguousarray(self.row_norms_f32[order])
        self.ids = _np.ascontiguousarray(self.ids[order])
        self.centroids_f32 = _np.ascontiguousarray(centroids)
        self.bucket_offsets_u32 = _np.ascontiguousarray(cuts)
        self.bucket_rows = [_np.arange(int(cuts[b]), int(cuts[b + 1]), dtype=_np.uint32) for b in range(n_buckets)]
        self.n_buckets = n_buckets

    def search(
        self,
        query: Sequence[float] | Any,
        *,
        top_k: int = 10,
        n_probes: int | None = 6,
        rerank_m: int = 64,
    ) -> list[tuple[int, float]]:
        """Return Top-K `(external_id, exact_cosine_score)` pairs."""
        assert _np is not None
        q = (
            query
            if isinstance(query, _np.ndarray) and query.dtype == _np.float32 and query.ndim == 1 and query.flags.c_contiguous
            else _np.ascontiguousarray(_np.asarray(query, dtype=_np.float32).reshape(-1))
        )
        if q.size != self.dim:
            raise ValueError(f"query dimension {q.size} != index dimension {self.dim}")
        k = max(1, min(int(top_k), self.n_rows))
        m_cap = max(k * 4, min(256, int(rerank_m)))

        lib = load_fascon_core_lib()
        if (
            lib is not None
            and hasattr(lib, "muse_fascon_ivf_buckets_topk_f32")
            and self.centroids_f32 is not None
            and self.bucket_offsets_u32 is not None
            and n_probes is not None
            and 0 < int(n_probes) < self.n_buckets
        ):
            probes = max(1, min(int(n_probes), self.n_buckets))
            out_idx = _np.empty(k, dtype=_np.uint32)
            out_sc = _np.empty(k, dtype=_np.float32)
            with _VEC_RERANK_LOCK:
                got = int(
                    lib.muse_fascon_ivf_buckets_topk_f32(
                        q.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                        self.q_matrix_i8.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),
                        self.matrix_f32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                        self.row_norms_f32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                        self.n_rows,
                        self.dim,
                        self.centroids_f32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                        self.bucket_offsets_u32.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                        self.n_buckets,
                        probes,
                        m_cap,
                        k,
                        out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                        out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                    )
                )
            return [(int(self.ids[int(out_idx[i])]), float(out_sc[i])) for i in range(got)]

        cand_rows = None
        if (
            self.centroids_f32 is not None
            and self.bucket_rows is not None
            and n_probes is not None
            and 0 < int(n_probes) < self.n_buckets
        ):
            probes = max(1, min(int(n_probes), self.n_buckets))
            c_scores = self.centroids_f32 @ q
            top_b = _np.argpartition(-c_scores, probes - 1)[:probes]
            non_empty = [self.bucket_rows[int(b)] for b in top_b if self.bucket_rows[int(b)].size > 0]
            if non_empty:
                cand_rows = non_empty[0] if len(non_empty) == 1 else _np.concatenate(non_empty)

        native_hits = ivf_int8_topk_fascon(
            q,
            self.q_matrix_i8,
            self.matrix_f32,
            self.row_norms_f32,
            candidate_rows_u32=cand_rows,
            rerank_m=m_cap,
            top_k=k,
        )
        if native_hits is not None:
            return [(int(self.ids[row_idx]), score) for row_idx, score in native_hits]

        # Transparent pure-NumPy fallback
        q_norm = float(_np.linalg.norm(q))
        if q_norm <= 1e-12:
            return []
        if cand_rows is not None and cand_rows.size > 0:
            sub_mat = self.matrix_f32[cand_rows]
            sub_norms = _np.where(self.row_norms_f32[cand_rows] > 1e-12, self.row_norms_f32[cand_rows], 1.0)
            sc = (sub_mat @ q) / (sub_norms * q_norm)
            sc[self.row_norms_f32[cand_rows] <= 1e-12] = 0.0
            kk = min(k, int(sc.size))
            top_local = _np.argsort(-sc)[:kk]
            return [(int(self.ids[int(cand_rows[int(i)])]), float(sc[int(i)])) for i in top_local]

        safe_norms = _np.where(self.row_norms_f32 > 1e-12, self.row_norms_f32, 1.0)
        sc = (self.matrix_f32 @ q) / (safe_norms * q_norm)
        sc[self.row_norms_f32 <= 1e-12] = 0.0
        top_idx = _np.argsort(-sc)[:k]
        return [(int(self.ids[int(i)]), float(sc[int(i)])) for i in top_idx]


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 21: Single-Pass RGB Visual Signature & Aesthetics Engine
# ─────────────────────────────────────────────────────────────────────────────

def _extract_rgb_buffer_strided(rgb_input: Any) -> tuple[Any, ctypes.POINTER(ctypes.c_uint8), int, int, int] | None:
    """Obtain a `(owner, ptr, w, h, pixel_stride)` pointer from a PIL Image or `(H, W, 3|4)` uint8 ndarray."""
    if hasattr(rgb_input, "mode") and hasattr(rgb_input, "size") and hasattr(rgb_input, "tobytes"):
        w, h = int(rgb_input.size[0]), int(rgb_input.size[1])
        if w <= 0 or h <= 0:
            return None
        zc_buf = getattr(rgb_input, "_fascon_rgbx_buf", None)
        if (
            _np is not None
            and rgb_input.mode in ("RGB", "RGBX")
            and isinstance(zc_buf, _np.ndarray)
            and zc_buf.dtype == _np.uint8
            and zc_buf.shape == (h, w, 4)
            and zc_buf.flags.c_contiguous
        ):
            return zc_buf, zc_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), w, h, 4
        img = rgb_input if rgb_input.mode == "RGB" else rgb_input.convert("RGB")
        raw3 = img.tobytes()
        ptr3 = ctypes.cast(ctypes.c_char_p(raw3), ctypes.POINTER(ctypes.c_uint8))
        return raw3, ptr3, w, h, 3
    if _np is not None:
        arr = _np.ascontiguousarray(_np.asarray(rgb_input, dtype=_np.uint8))
        if arr.ndim != 3 or arr.shape[2] not in (3, 4) or arr.shape[0] == 0 or arr.shape[1] == 0:
            return None
        h, w, st = int(arr.shape[0]), int(arr.shape[1]), int(arr.shape[2])
        return arr, arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), w, h, st
    return None


def _extract_rgb_buffer(rgb_input: Any) -> tuple[Any, ctypes.POINTER(ctypes.c_uint8), int, int] | None:
    """Obtain a contiguous 3-byte `RGB24` pointer from a PIL RGB Image or `(H, W, 3)` uint8 ndarray."""
    if hasattr(rgb_input, "mode") and hasattr(rgb_input, "size") and hasattr(rgb_input, "tobytes"):
        img = rgb_input if rgb_input.mode == "RGB" else rgb_input.convert("RGB")
        w, h = int(img.size[0]), int(img.size[1])
        if w <= 0 or h <= 0:
            return None
        raw = img.tobytes()
        ptr = ctypes.cast(ctypes.c_char_p(raw), ctypes.POINTER(ctypes.c_uint8))
        return raw, ptr, w, h
    if _np is not None:
        arr = _np.ascontiguousarray(_np.asarray(rgb_input, dtype=_np.uint8))
        if arr.ndim != 3 or arr.shape[2] != 3 or arr.shape[0] == 0 or arr.shape[1] == 0:
            return None
        h, w = int(arr.shape[0]), int(arr.shape[1])
        return arr, arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), w, h
    return None


def rgb_visual_signature_fascon(rgb_input: Any) -> dict[str, Any] | None:
    """Pillar 21/27: AVX2-channelized single-pass RGB mean/std, BT.601 luma/contrast, HSV sat, & 48-bin histogram."""
    lib = load_fascon_core_lib()
    if lib is None:
        return None
    has_strided = hasattr(lib, "muse_fascon_rgb_visual_signature_strided_u8")
    if not has_strided and not hasattr(lib, "muse_fascon_rgb_visual_signature_u8"):
        return None

    mean_rgb = (ctypes.c_double * 3)()
    std_rgb = (ctypes.c_double * 3)()
    luma_mean = ctypes.c_double(0.0)
    luma_std = ctypes.c_double(0.0)
    sat_mean = ctypes.c_double(0.0)
    hist48 = (ctypes.c_double * 48)()

    if has_strided:
        extracted_s = _extract_rgb_buffer_strided(rgb_input)
        if extracted_s is None:
            return None
        _owner, ptr, w, h, stride = extracted_s
        rc = int(
            lib.muse_fascon_rgb_visual_signature_strided_u8(
                ptr,
                w * h,
                stride,
                mean_rgb,
                std_rgb,
                ctypes.byref(luma_mean),
                ctypes.byref(luma_std),
                ctypes.byref(sat_mean),
                hist48,
            )
        )
    else:
        extracted = _extract_rgb_buffer(rgb_input)
        if extracted is None:
            return None
        _owner, ptr, w, h = extracted
        rc = int(
            lib.muse_fascon_rgb_visual_signature_u8(
                ptr,
                w * h,
                mean_rgb,
                std_rgb,
                ctypes.byref(luma_mean),
                ctypes.byref(luma_std),
                ctypes.byref(sat_mean),
                hist48,
            )
        )
    if rc != 0:
        return None
    return {
        "width": w,
        "height": h,
        "mean_rgb": [float(mean_rgb[0]), float(mean_rgb[1]), float(mean_rgb[2])],
        "std_rgb": [float(std_rgb[0]), float(std_rgb[1]), float(std_rgb[2])],
        "luma_mean": float(luma_mean.value),
        "luma_std": float(luma_std.value),
        "hsv_sat_mean": float(sat_mean.value),
        "color_hist_48": [float(hist48[i]) for i in range(48)],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 22 & 26: Single-Pass RGB Cinematic Scrim Blend (Zero-Copy PIL Output) & Backdrop
# ─────────────────────────────────────────────────────────────────────────────

def scrim_blend_rgb_fascon(
    rgb_input: Any,
    scrim_rgb: tuple[int, int, int],
    row_alphas: Sequence[int] | Any,
) -> Any | None:
    """Pillar 22a/26: Single-pass division-free RGB vertical scrim alpha compositor (0 LSB Pillow parity).

    On the PIL path, writes 4-byte `RGBX` directly into a backing ndarray and wraps it zero-copy via
    `Image.frombuffer('RGBX', ..., 'raw', 'RGBX', 0, 1) + setmode('RGB')` (eliminating `Image.frombytes`).
    """
    lib = load_fascon_core_lib()
    if lib is None or _np is None:
        return None
    is_pil = hasattr(rgb_input, "mode") and hasattr(rgb_input, "size") and hasattr(rgb_input, "tobytes")
    sr = max(0, min(255, int(scrim_rgb[0])))
    sg = max(0, min(255, int(scrim_rgb[1])))
    sb = max(0, min(255, int(scrim_rgb[2])))

    if is_pil and hasattr(lib, "muse_fascon_scrim_blend_rgb_to_rgbx_u8"):
        extracted_s = _extract_rgb_buffer_strided(rgb_input)
        if extracted_s is None:
            return None
        _owner, src_ptr, w, h, src_stride = extracted_s
        alphas = _np.ascontiguousarray(_np.asarray(row_alphas, dtype=_np.uint8).reshape(-1))
        if int(alphas.size) != h:
            return None
        out_rgbx = _np.empty((h, w, 4), dtype=_np.uint8)
        rc = int(
            lib.muse_fascon_scrim_blend_rgb_to_rgbx_u8(
                src_ptr,
                src_stride,
                w,
                h,
                sr,
                sg,
                sb,
                alphas.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
                out_rgbx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            )
        )
        if rc != 0:
            return None
        from PIL import Image

        pil_out = Image.Image()._new(Image.core.map_buffer(out_rgbx, (w, h), "raw", 0, ("RGB", 0, 1)))
        pil_out.readonly = 0
        pil_out._fascon_rgbx_buf = out_rgbx
        return pil_out

    if not hasattr(lib, "muse_fascon_scrim_blend_rgb_u8"):
        return None
    extracted = _extract_rgb_buffer(rgb_input)
    if extracted is None:
        return None
    _owner, src_ptr, w, h = extracted
    alphas = _np.ascontiguousarray(_np.asarray(row_alphas, dtype=_np.uint8).reshape(-1))
    if int(alphas.size) != h:
        return None
    out = _np.empty((h, w, 3), dtype=_np.uint8)
    rc = int(
        lib.muse_fascon_scrim_blend_rgb_u8(
            src_ptr,
            w,
            h,
            sr,
            sg,
            sb,
            alphas.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        )
    )
    if rc != 0:
        return None
    if is_pil:
        from PIL import Image

        return Image.frombytes("RGB", (w, h), out.data)
    return out


def render_radial_backdrop_rgb_fascon(
    width: int,
    height: int,
    *,
    cx: float = 170.0,
    cy: float = 340.0,
    rx: float = 760.0,
    ry: float = 850.0,
    base_rgb: tuple[int, int, int] = (7, 12, 29),
    grad_rgb: tuple[int, int, int] = (9, 12, 28),
    glow_rgb: tuple[int, int, int] = (14, 27, 43),
) -> Any | None:
    """Pillar 22b: Zero-temporary-heap single-pass 2D radial-glow + vertical-gradient RGB backdrop (`0 LSB`)."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_render_radial_backdrop_rgb_u8"):
        return None
    w, h = int(width), int(height)
    if w <= 0 or h <= 0 or rx <= 0.0 or ry <= 0.0:
        return None
    b_arr = (ctypes.c_int32 * 3)(int(base_rgb[0]), int(base_rgb[1]), int(base_rgb[2]))
    gr_arr = (ctypes.c_int32 * 3)(int(grad_rgb[0]), int(grad_rgb[1]), int(grad_rgb[2]))
    gl_arr = (ctypes.c_int32 * 3)(int(glow_rgb[0]), int(glow_rgb[1]), int(glow_rgb[2]))
    out = _np.empty((h, w, 3), dtype=_np.uint8)
    rc = int(
        lib.muse_fascon_render_radial_backdrop_rgb_u8(
            w,
            h,
            float(cx),
            float(cy),
            float(rx),
            float(ry),
            b_arr,
            gr_arr,
            gl_arr,
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        )
    )
    if rc != 0:
        return None
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 23: Zero-Allocation UTF-8 Batch SimHash64 & `bump_arena` Okapi BM25
# ─────────────────────────────────────────────────────────────────────────────

def _py_splitmix64(x: int) -> int:
    x = (x ^ (x >> 30)) & _MASK64
    x = (x * 0xBF58476D1CE4E5B9) & _MASK64
    x = (x ^ (x >> 27)) & _MASK64
    x = (x * 0x94D049BB133111EB) & _MASK64
    return (x ^ (x >> 31)) & _MASK64


def _py_fnv1a_ascii_lower(word: str) -> int:
    h = 14695981039346656037
    for ch in word:
        b = ord(ch)
        if 65 <= b <= 90:
            b += 32
        h = ((h ^ b) * 1099511628211) & _MASK64
    return _py_splitmix64(h)


def _py_simhash64_splitmix(text: str) -> int:
    """Bit-exact pure-Python reference matching `muse_fascon_simhash64_utf8_batch`."""
    s = str(text or "")
    if not s:
        return 0
    weights = [0] * 64
    prev_h = 0
    has_tok = False
    for m in _PY_WORD_OR_CJK_RE.finditer(s):
        chunk = m.group(0)
        if ord(chunk[0]) < 128:
            th = _py_fnv1a_ascii_lower(chunk)
            for bit in range(64):
                weights[bit] += 1 if ((th >> bit) & 1) else -1
            if has_tok:
                bh = _py_splitmix64(((prev_h * 0x9E3779B97F4A7C15) + th) & _MASK64)
                for bit in range(64):
                    weights[bit] += 1 if ((bh >> bit) & 1) else -1
            prev_h = th
            has_tok = True
        else:
            for ch in chunk:
                th = _py_splitmix64(0xC6A4A7935BD1E995 ^ ord(ch))
                for bit in range(64):
                    weights[bit] += 1 if ((th >> bit) & 1) else -1
                if has_tok:
                    bh = _py_splitmix64(((prev_h * 0x9E3779B97F4A7C15) + th) & _MASK64)
                    for bit in range(64):
                        weights[bit] += 1 if ((bh >> bit) & 1) else -1
                prev_h = th
                has_tok = True
    if not has_tok:
        return 0
    fp = 0
    for bit in range(64):
        if weights[bit] > 0:
            fp |= 1 << bit
    return fp


def pack_utf8_corpus(texts: Sequence[str]) -> tuple[bytes, Any]:
    """Pack `N` Python strings into a single contiguous UTF-8 byte blob + `(N + 1)` uint32 offset array."""
    if _np is None:
        raise RuntimeError("NumPy is required for pack_utf8_corpus")
    n = len(texts)
    if n == 0:
        return b"", _np.zeros(1, dtype=_np.uint32)
    encoded = [str(t or "").encode("utf-8", "replace") for t in texts]
    blob = b"".join(encoded)
    lengths = _np.fromiter((len(b) for b in encoded), dtype=_np.uint32, count=n)
    offsets = _np.empty(n + 1, dtype=_np.uint32)
    offsets[0] = 0
    _np.cumsum(lengths, dtype=_np.uint32, out=offsets[1:])
    return blob, offsets


def simhash64_utf8_batch_fascon(texts: Sequence[str]) -> Any | None:
    """Pillar 23a: Single-FFI-call native UTF-8 batch 64-bit SimHash fingerprinter returning `uint64` ndarray."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_simhash64_utf8_batch"):
        return None
    n = len(texts)
    if n == 0:
        return _np.empty(0, dtype=_np.uint64)
    blob, offsets = pack_utf8_corpus(texts)
    if len(blob) == 0:
        return _np.zeros(n, dtype=_np.uint64)
    buf_ptr = ctypes.cast(ctypes.c_char_p(blob), ctypes.POINTER(ctypes.c_uint8))
    out_fps = _np.empty(n, dtype=_np.uint64)
    done = int(
        lib.muse_fascon_simhash64_utf8_batch(
            buf_ptr,
            offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            n,
            out_fps.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
        )
    )
    return out_fps if done == n else None


def simhash64_batch_fast(texts: Sequence[str]) -> list[int]:
    """Batch-compute 64-bit SimHash fingerprints natively via Fascon with bit-exact Python fallback."""
    arr = simhash64_utf8_batch_fascon(texts)
    if arr is not None:
        return [int(x) for x in arr.tolist()]
    return [_py_simhash64_splitmix(t) for t in texts]


def _py_tokenize_query_hashes(query: str, max_hashes: int = 64) -> list[int]:
    hashes: list[int] = []
    seen: set[int] = set()
    for m in _PY_WORD_OR_CJK_RE.finditer(str(query or "")):
        if len(hashes) >= max_hashes:
            break
        chunk = m.group(0)
        if ord(chunk[0]) < 128:
            th = _py_fnv1a_ascii_lower(chunk)
            if th not in seen:
                seen.add(th)
                hashes.append(th)
        else:
            if len(chunk) == 1:
                uh = _py_splitmix64(0x9E3779B97F4A7C15 ^ ord(chunk[0]))
                if uh not in seen:
                    seen.add(uh)
                    hashes.append(uh)
            else:
                for i in range(len(chunk) - 1):
                    if len(hashes) >= max_hashes:
                        break
                    cp_a = ord(chunk[i])
                    cp_b = ord(chunk[i + 1])
                    bh = _py_splitmix64(0x517CC1B727220A95 ^ ((cp_a << 21) | cp_b))
                    if bh not in seen:
                        seen.add(bh)
                        hashes.append(bh)
    return hashes


def _py_doc_bm25_tokens(text: str) -> list[int]:
    tokens: list[int] = []
    for m in _PY_WORD_OR_CJK_RE.finditer(str(text or "")):
        chunk = m.group(0)
        if ord(chunk[0]) < 128:
            tokens.append(_py_fnv1a_ascii_lower(chunk))
        else:
            for ch in chunk:
                tokens.append(_py_splitmix64(0x9E3779B97F4A7C15 ^ ord(ch)))
            for i in range(len(chunk) - 1):
                tokens.append(_py_splitmix64(0x517CC1B727220A95 ^ ((ord(chunk[i]) << 21) | ord(chunk[i + 1]))))
    return tokens


def bm25_utf8_topk_fascon(
    utf8_blob: bytes,
    doc_offsets_u32: Any,
    query: str,
    *,
    k1: float = 1.5,
    b: float = 0.75,
    top_k: int = 20,
    return_all_scores: bool = False,
) -> tuple[list[tuple[int, float]], Any | None] | None:
    """Pillar 23b: L1-bitmap-filtered single-pass UTF-8 Okapi BM25 scorer + `bump_arena` Top-K."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None:
        return None
    has_fast_q = hasattr(lib, "muse_fascon_bm25_utf8_query_topk_f32")
    if not has_fast_q and (
        not hasattr(lib, "muse_fascon_bm25_utf8_topk_f32")
        or not hasattr(lib, "muse_fascon_tokenize_query_hashes_utf8")
    ):
        return None
    offsets = (
        doc_offsets_u32
        if isinstance(doc_offsets_u32, _np.ndarray) and doc_offsets_u32.dtype == _np.uint32 and doc_offsets_u32.ndim == 1 and doc_offsets_u32.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(doc_offsets_u32, dtype=_np.uint32).reshape(-1))
    )
    if offsets.size < 2:
        return [], (_np.empty(0, dtype=_np.float32) if return_all_scores else None)
    n_docs = int(offsets.size - 1)
    q_bytes = str(query or "").encode("utf-8", "replace")
    if not q_bytes or len(utf8_blob) == 0:
        return [], (_np.zeros(n_docs, dtype=_np.float32) if return_all_scores else None)

    q_ptr = ctypes.cast(ctypes.c_char_p(q_bytes), ctypes.POINTER(ctypes.c_uint8))
    k = max(1, min(256, int(top_k), n_docs))
    out_idx = _np.empty(k, dtype=_np.uint32)
    out_sc = _np.empty(k, dtype=_np.float32)
    all_sc = _np.empty(n_docs, dtype=_np.float32) if return_all_scores else None
    all_ptr = (
        all_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        if all_sc is not None
        else ctypes.POINTER(ctypes.c_float)()
    )
    buf_ptr = ctypes.cast(ctypes.c_char_p(utf8_blob), ctypes.POINTER(ctypes.c_uint8))

    if has_fast_q:
        with _BM25_ARENA_LOCK:
            got = int(
                lib.muse_fascon_bm25_utf8_query_topk_f32(
                    buf_ptr,
                    offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                    n_docs,
                    q_ptr,
                    len(q_bytes),
                    float(k1),
                    float(b),
                    k,
                    out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                    out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                    all_ptr,
                )
            )
        return [(int(out_idx[i]), float(out_sc[i])) for i in range(got)], all_sc

    q_hashes = _np.empty(64, dtype=_np.uint64)
    n_terms = int(
        lib.muse_fascon_tokenize_query_hashes_utf8(
            q_ptr,
            len(q_bytes),
            q_hashes.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
            64,
        )
    )
    if n_terms == 0:
        return [], (_np.zeros(n_docs, dtype=_np.float32) if return_all_scores else None)
    with _BM25_ARENA_LOCK:
        got = int(
            lib.muse_fascon_bm25_utf8_topk_f32(
                buf_ptr,
                offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                n_docs,
                q_hashes.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
                n_terms,
                float(k1),
                float(b),
                k,
                out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                all_ptr,
            )
        )
    return [(int(out_idx[i]), float(out_sc[i])) for i in range(got)], all_sc


def build_bm25_csr_fascon(utf8_blob: bytes, doc_offsets_u32: Any) -> Any | None:
    """Build a relocatable pointer-free native CSR inverted postings blob (`np.uint8`) in 1 FFI call."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_bm25_csr_build_u8"):
        return None
    offsets = _np.ascontiguousarray(_np.asarray(doc_offsets_u32, dtype=_np.uint32).reshape(-1))
    if offsets.size < 2 or len(utf8_blob) == 0:
        return None
    n_docs = int(offsets.size - 1)
    buf_ptr = ctypes.cast(ctypes.c_char_p(utf8_blob), ctypes.POINTER(ctypes.c_uint8))
    off_ptr = offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32))
    cap = max(8192, len(utf8_blob) * 3 + n_docs * 8)
    csr = _np.empty(cap, dtype=_np.uint8)
    needed = int(
        lib.muse_fascon_bm25_csr_build_u8(
            buf_ptr,
            off_ptr,
            n_docs,
            csr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            cap,
        )
    )
    if needed == 0:
        return None
    if needed > cap:
        csr = _np.empty(needed, dtype=_np.uint8)
        needed2 = int(
            lib.muse_fascon_bm25_csr_build_u8(
                buf_ptr,
                off_ptr,
                n_docs,
                csr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
                needed,
            )
        )
        if needed2 == 0 or needed2 > needed:
            return None
        return csr[:needed2].copy()
    return csr[:needed].copy()


def bm25_csr_topk_fascon(
    csr_blob_u8: Any,
    n_docs: int,
    query: str,
    *,
    k1: float = 1.5,
    b: float = 0.75,
    top_k: int = 20,
    return_all_scores: bool = False,
) -> tuple[list[tuple[int, float]], Any | None] | None:
    """Sub-millisecond CSR inverted-index Okapi BM25 scorer + `bump_arena` Top-K."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_bm25_csr_topk_f32"):
        return None
    csr = (
        csr_blob_u8
        if isinstance(csr_blob_u8, _np.ndarray) and csr_blob_u8.dtype == _np.uint8 and csr_blob_u8.ndim == 1 and csr_blob_u8.flags.c_contiguous
        else _np.ascontiguousarray(_np.asarray(csr_blob_u8, dtype=_np.uint8).reshape(-1))
    )
    if csr.size < 32 or n_docs <= 0:
        return [], (_np.empty(0, dtype=_np.float32) if return_all_scores else None)
    q_bytes = str(query or "").encode("utf-8", "replace")
    if not q_bytes:
        return [], (_np.zeros(n_docs, dtype=_np.float32) if return_all_scores else None)

    k = max(1, min(256, int(top_k), int(n_docs)))
    out_idx = _np.empty(k, dtype=_np.uint32)
    out_sc = _np.empty(k, dtype=_np.float32)
    all_sc = _np.empty(int(n_docs), dtype=_np.float32) if return_all_scores else None
    all_ptr = (
        all_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        if all_sc is not None
        else ctypes.POINTER(ctypes.c_float)()
    )
    q_ptr = ctypes.cast(ctypes.c_char_p(q_bytes), ctypes.POINTER(ctypes.c_uint8))
    with _BM25_ARENA_LOCK:
        got = int(
            lib.muse_fascon_bm25_csr_topk_f32(
                csr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
                int(csr.size),
                q_ptr,
                len(q_bytes),
                float(k1),
                float(b),
                k,
                out_idx.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                out_sc.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                all_ptr,
            )
        )
    return [(int(out_idx[i]), float(out_sc[i])) for i in range(got)], all_sc


class FasconUtf8Bm25Index:
    """Contiguous UTF-8 + CSR inverted-postings Okapi BM25 engine with pure-Python parity fallback."""

    def __init__(self, texts: Sequence[str], ids: Sequence[int] | None = None) -> None:
        self._texts = [str(t or "") for t in texts]
        self.n_docs = len(self._texts)
        self.ids = [int(x) for x in ids] if ids is not None else list(range(self.n_docs))
        if len(self.ids) != self.n_docs:
            raise ValueError("ids length must match texts count")
        if _np is not None:
            self.utf8_blob, self.offsets_u32 = pack_utf8_corpus(self._texts)
            self.csr_u8 = build_bm25_csr_fascon(self.utf8_blob, self.offsets_u32)
        else:
            self.utf8_blob, self.offsets_u32, self.csr_u8 = b"", None, None

    def search(
        self,
        query: str,
        *,
        top_k: int = 20,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> list[tuple[int, float]]:
        """Return Top-K `(external_id, bm25_score)` pairs."""
        if self.n_docs == 0:
            return []
        if self.csr_u8 is not None:
            csr_res = bm25_csr_topk_fascon(
                self.csr_u8,
                self.n_docs,
                query,
                k1=k1,
                b=b,
                top_k=top_k,
                return_all_scores=False,
            )
            if csr_res is not None:
                hits, _ = csr_res
                return [(self.ids[doc_idx], score) for doc_idx, score in hits]
        if self.offsets_u32 is not None:
            native = bm25_utf8_topk_fascon(
                self.utf8_blob,
                self.offsets_u32,
                query,
                k1=k1,
                b=b,
                top_k=top_k,
                return_all_scores=False,
            )
            if native is not None:
                hits, _ = native
                return [(self.ids[doc_idx], score) for doc_idx, score in hits]

        # Exact Okapi BM25 pure-Python fallback with identical SplitMix64 tokenization
        q_hashes = _py_tokenize_query_hashes(query)
        if not q_hashes:
            return []
        q_set = set(q_hashes)
        df = {h: 0 for h in q_hashes}
        matched_docs: list[tuple[int, int, dict[int, int]]] = []
        total_dl = 0
        for d_idx, txt in enumerate(self._texts):
            toks = _py_doc_bm25_tokens(txt)
            # Note: CJK doc_len counts unigrams (1 per CJK char + 1 per ASCII word) in native scanner
            dl = 0
            for m in _PY_WORD_OR_CJK_RE.finditer(txt):
                chunk = m.group(0)
                dl += 1 if ord(chunk[0]) < 128 else len(chunk)
            total_dl += dl
            tf_map: dict[int, int] = {}
            for th in toks:
                if th in q_set:
                    tf_map[th] = tf_map.get(th, 0) + 1
            if tf_map:
                for th in tf_map:
                    df[th] += 1
                matched_docs.append((d_idx, dl, tf_map))
        if not matched_docs:
            return []
        avgdl = (total_dl / float(self.n_docs)) if total_dl > 0 else 1.0
        idf = {
            h: math.log(1.0 + (self.n_docs - df[h] + 0.5) / (df[h] + 0.5))
            for h in q_hashes
        }
        scored: list[tuple[float, int]] = []
        for d_idx, dl, tf_map in matched_docs:
            norm_k = k1 * (1.0 - b + b * (dl / avgdl))
            sc = sum(idf[th] * ((tf * (k1 + 1.0)) / (tf + norm_k)) for th, tf in tf_map.items())
            scored.append((sc, d_idx))
        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        lim = max(1, min(int(top_k), len(scored)))
        return [(self.ids[d_idx], float(sc)) for sc, d_idx in scored[:lim]]


def _py_build_bm25_inverted_index(texts: Sequence[str]) -> tuple[dict[int, list[tuple[int, int]]], list[int], float]:
    """Pure-Python SplitMix64 inverted-postings builder baseline matching native CSR tokenization."""
    postings: dict[int, list[tuple[int, int]]] = {}
    doc_lens: list[int] = [0] * len(texts)
    total_dl = 0
    for d_idx, raw in enumerate(texts):
        txt = str(raw or "")
        dl = 0
        tf_map: dict[int, int] = {}
        for m in _PY_WORD_OR_CJK_RE.finditer(txt):
            chunk = m.group(0)
            if ord(chunk[0]) < 128:
                dl += 1
                th = _py_fnv1a_ascii_lower(chunk)
                tf_map[th] = tf_map.get(th, 0) + 1
            else:
                dl += len(chunk)
                for ch in chunk:
                    uh = _py_splitmix64(0x9E3779B97F4A7C15 ^ ord(ch))
                    tf_map[uh] = tf_map.get(uh, 0) + 1
                for i in range(len(chunk) - 1):
                    bh = _py_splitmix64(0x517CC1B727220A95 ^ ((ord(chunk[i]) << 21) | ord(chunk[i + 1])))
                    tf_map[bh] = tf_map.get(bh, 0) + 1
        doc_lens[d_idx] = dl
        total_dl += dl
        for th, tf in tf_map.items():
            lst = postings.get(th)
            if lst is None:
                postings[th] = [(d_idx, tf)]
            else:
                lst.append((d_idx, tf))
    avgdl = (total_dl / float(len(texts))) if texts and total_dl > 0 else 1.0
    return postings, doc_lens, avgdl


def benchmark_bm25_csr_build_fascon(
    texts: Sequence[str],
    *,
    query: str = "Fascon BM25 向量索引",
    warmup: int = 1,
    repeats: int = 5,
    top_k: int = 10,
) -> dict[str, Any]:
    """Standalone CSR inverted-index build & query amortization benchmark (Phase 6 Item 3)."""
    clean_texts = [str(t or "") for t in texts]
    n_docs = len(clean_texts)
    reps = max(1, int(repeats))
    warm = max(0, int(warmup))
    if _np is None or n_docs == 0:
        return {
            "native_available": False,
            "n_docs": n_docs,
            "utf8_bytes": 0,
            "csr_blob_bytes": 0,
            "pack_utf8_ms": 0.0,
            "native_csr_build_only_ms": 0.0,
            "native_csr_total_init_ms": 0.0,
            "python_inverted_build_ms": 0.0,
            "build_speedup_vs_python": 0.0,
            "total_init_speedup_vs_python": 0.0,
            "csr_throughput_docs_per_sec": 0.0,
            "csr_throughput_mb_per_sec": 0.0,
            "native_csr_query_ms": 0.0,
            "native_stateless_query_ms": 0.0,
            "amortize_queries": 0.0,
        }

    for _ in range(warm):
        b0, o0 = pack_utf8_corpus(clean_texts)
        _ = build_bm25_csr_fascon(b0, o0)

    pack_times: list[float] = []
    utf8_blob = b""
    offsets_u32 = None
    for _ in range(reps):
        t0 = time.perf_counter()
        utf8_blob, offsets_u32 = pack_utf8_corpus(clean_texts)
        pack_times.append((time.perf_counter() - t0) * 1000.0)

    csr_times: list[float] = []
    csr_blob = None
    for _ in range(reps):
        t0 = time.perf_counter()
        csr_blob = build_bm25_csr_fascon(utf8_blob, offsets_u32)
        csr_times.append((time.perf_counter() - t0) * 1000.0)

    py_times: list[float] = []
    for _ in range(max(1, min(reps, 3))):
        t0 = time.perf_counter()
        _py_build_bm25_inverted_index(clean_texts)
        py_times.append((time.perf_counter() - t0) * 1000.0)

    pack_ms = float(statistics.median(pack_times))
    py_build_ms = float(statistics.median(py_times))
    utf8_bytes = len(utf8_blob)

    if csr_blob is None:
        return {
            "native_available": False,
            "n_docs": n_docs,
            "utf8_bytes": utf8_bytes,
            "csr_blob_bytes": 0,
            "pack_utf8_ms": round(pack_ms, 4),
            "native_csr_build_only_ms": 0.0,
            "native_csr_total_init_ms": 0.0,
            "python_inverted_build_ms": round(py_build_ms, 4),
            "build_speedup_vs_python": 0.0,
            "total_init_speedup_vs_python": 0.0,
            "csr_throughput_docs_per_sec": 0.0,
            "csr_throughput_mb_per_sec": 0.0,
            "native_csr_query_ms": 0.0,
            "native_stateless_query_ms": 0.0,
            "amortize_queries": 0.0,
        }

    csr_ms = float(statistics.median(csr_times))
    total_init_ms = pack_ms + csr_ms
    csr_bytes = int(csr_blob.size)

    csr_q_times: list[float] = []
    stateless_q_times: list[float] = []
    for _ in range(reps):
        t0 = time.perf_counter()
        bm25_csr_topk_fascon(csr_blob, n_docs, query, top_k=top_k)
        csr_q_times.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        bm25_utf8_topk_fascon(utf8_blob, offsets_u32, query, top_k=top_k)
        stateless_q_times.append((time.perf_counter() - t1) * 1000.0)

    csr_q_ms = float(statistics.median(csr_q_times))
    stateless_q_ms = float(statistics.median(stateless_q_times))
    saved_per_q = max(0.0, stateless_q_ms - csr_q_ms)
    amortize_q = (csr_ms / saved_per_q) if saved_per_q > 1e-6 else 0.0
    sec = max(1e-9, csr_ms / 1000.0)

    return {
        "native_available": True,
        "n_docs": n_docs,
        "utf8_bytes": utf8_bytes,
        "csr_blob_bytes": csr_bytes,
        "pack_utf8_ms": round(pack_ms, 4),
        "native_csr_build_only_ms": round(csr_ms, 4),
        "native_csr_total_init_ms": round(total_init_ms, 4),
        "python_inverted_build_ms": round(py_build_ms, 4),
        "build_speedup_vs_python": round(py_build_ms / max(1e-6, csr_ms), 2),
        "total_init_speedup_vs_python": round(py_build_ms / max(1e-6, total_init_ms), 2),
        "csr_throughput_docs_per_sec": round(n_docs / sec, 1),
        "csr_throughput_mb_per_sec": round((utf8_bytes / (1024.0 * 1024.0)) / sec, 2),
        "native_csr_query_ms": round(csr_q_ms, 4),
        "native_stateless_query_ms": round(stateless_q_ms, 4),
        "amortize_queries": round(amortize_q, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 24: Fused Coupled-Phasor Dual-Persona Podcast Episode PCM16 Synth
# ─────────────────────────────────────────────────────────────────────────────

def synth_podcast_episode_pcm16_fascon(
    turns: Sequence[dict[str, Any]],
    *,
    sample_rate: int = 22050,
    host_a_hz: float = 248.0,
    host_b_hz: float = 182.0,
    pause_sec: float = 0.14,
) -> tuple[bytes, int] | None:
    """Pillar 24: Fused single-pass intro chime + N prosodic turns + outro chord stereo PCM16 synth."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_synth_podcast_episode_i16"):
        return None
    sr = int(sample_rate)
    if sr <= 0:
        return None
    n_turns = len(turns)
    sides = _np.empty(max(1, n_turns), dtype=_np.uint8)
    samples = _np.empty(max(1, n_turns), dtype=_np.uint32)
    pause_n = max(0, int(sr * float(pause_sec)))
    intro_n = int(sr * 0.55)
    outro_n = int(sr * 0.45)
    total_frames = intro_n + outro_n

    for idx, turn in enumerate(turns):
        side = str(turn.get("side") or ("A" if idx % 2 == 0 else "B"))
        sides[idx] = 0 if side == "A" else 1
        text_len = max(12, len(str(turn.get("text") or "")))
        dur_s = min(1.35, max(0.65, text_len * 0.018))
        tn = int(sr * dur_s)
        samples[idx] = tn
        total_frames += tn + pause_n

    if total_frames <= 0:
        return None
    out = _np.empty((total_frames, 2), dtype="<i2")
    written = int(
        lib.muse_fascon_synth_podcast_episode_i16(
            sr,
            float(host_a_hz),
            float(host_b_hz),
            sides.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            samples.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            n_turns,
            pause_n,
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            total_frames,
        )
    )
    if written != total_frames:
        return None
    return out.tobytes(), written


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 25: Zero-Bounds-Check `0..4096` Fast JSONL Reverse-Tail Scanner & Cache
# ─────────────────────────────────────────────────────────────────────────────

def jsonl_tail_scan_fascon(
    raw_bytes: bytes,
    *,
    limit: int = 20,
    count_total: bool = False,
) -> tuple[list[tuple[int, int]], int | None] | None:
    """Pillar 25: Native Fascon `0..4096` JSONL record counter & newest-first tail line-slice finder."""
    lib = load_fascon_core_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_jsonl_tail_scan_u8"):
        return None
    n = len(raw_bytes)
    if n == 0:
        return [], (0 if count_total else None)
    lim = max(0, int(limit))
    starts = _np.empty(max(1, lim), dtype=_np.uint32)
    lens = _np.empty(max(1, lim), dtype=_np.uint32)
    total_v = ctypes.c_uint64(0)
    total_ptr = ctypes.byref(total_v) if count_total else ctypes.POINTER(ctypes.c_uint64)()
    buf_ptr = ctypes.cast(ctypes.c_char_p(raw_bytes), ctypes.POINTER(ctypes.c_uint8))
    found = int(
        lib.muse_fascon_jsonl_tail_scan_u8(
            buf_ptr,
            n,
            lim,
            starts.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            lens.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            total_ptr,
        )
    )
    spans = [(int(starts[i]), int(lens[i])) for i in range(found)]
    return spans, (int(total_v.value) if count_total else None)


def read_jsonl_tail_fast(
    path: str | Path,
    *,
    limit: int = 20,
    newest_first: bool = True,
    on_line_error: Callable[[Exception], None] | None = None,
    on_file_error: Callable[[Exception], None] | None = None,
) -> list[dict[str, Any]]:
    """Fast tail-window + `(mtime_ns, size)` cached JSONL reader backed by Fascon `jsonl_tail_scan_u8`.

    Eliminates full-file `read_text().splitlines()` + O(N) `json.loads` across large append-only logs,
    parsing only the trailing `limit` dict records while preserving exact error-journal semantics.
    """
    fp = Path(path)
    lim = max(1, int(limit))
    try:
        st = fp.stat()
    except OSError:
        return []
    if st.st_size == 0:
        return []

    cache_key = str(fp.resolve())
    mtime_ns = int(st.st_mtime_ns)
    fsize = int(st.st_size)

    with _JSONL_CACHE_LOCK:
        cached = _JSONL_TAIL_CACHE.get(cache_key)
        if cached is not None and cached[0] == mtime_ns and cached[1] == fsize and cached[2] >= lim:
            _JSONL_TAIL_CACHE.move_to_end(cache_key)
            sliced = [dict(row) for row in cached[3][:lim]]
            if not newest_first:
                sliced.reverse()
            return sliced

    # Adaptive tail-window seek: start with max(64 KiB, lim * 2048 B) and double until `lim` valid dicts or BOF
    window = min(fsize, max(65536, lim * 2048))
    newest_rows: list[dict[str, Any]] = []
    try:
        with fp.open("rb") as fh:
            while True:
                offset = max(0, fsize - window)
                fh.seek(offset)
                chunk = fh.read(fsize - offset)
                if offset > 0:
                    nl_pos = chunk.find(b"\n")
                    if nl_pos < 0:
                        if window >= fsize:
                            break
                        window = min(fsize, window * 4)
                        continue
                    chunk = chunk[nl_pos + 1 :]

                newest_rows.clear()
                # Scan slightly more than `lim` raw lines to absorb any malformed/non-dict trailing lines
                scan_cap = lim + 8
                native_scan = jsonl_tail_scan_fascon(chunk, limit=scan_cap, count_total=False)
                if native_scan is not None:
                    spans, _ = native_scan
                    raw_slices = [chunk[s : s + ln] for s, ln in spans]
                else:
                    lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
                    lines.reverse()
                    raw_slices = lines[:scan_cap]

                for raw_ln in raw_slices:
                    try:
                        obj = json.loads(raw_ln.decode("utf-8", errors="replace"))
                        if isinstance(obj, dict):
                            newest_rows.append(obj)
                            if len(newest_rows) >= lim:
                                break
                    except json.JSONDecodeError as exc:
                        if on_line_error is not None:
                            on_line_error(exc)

                if len(newest_rows) >= lim or offset == 0:
                    break
                window = min(fsize, window * 4)
    except OSError as exc:
        if on_file_error is not None:
            on_file_error(exc)
        return []

    with _JSONL_CACHE_LOCK:
        _JSONL_TAIL_CACHE[cache_key] = (mtime_ns, fsize, len(newest_rows) if offset == 0 and len(newest_rows) < lim else lim, [dict(r) for r in newest_rows])
        _JSONL_TAIL_CACHE.move_to_end(cache_key)
        while len(_JSONL_TAIL_CACHE) > _JSONL_CACHE_MAX_FILES:
            _JSONL_TAIL_CACHE.popitem(last=False)

    out = [dict(r) for r in newest_rows[:lim]]
    if not newest_first:
        out.reverse()
    return out
