"""Transparent 3-tier native DSP & frame-analysis accelerator for Muse.

Tier 1: Native Rust cdylib (`muse_native_dsp.dll` / `.so` / `.dylib`) via `ctypes`
        zero-copy NumPy buffers (25x-125x faster than pure Python).
Tier 2: Vectorized NumPy (20x-80x faster than pure Python, zero extra toolchain).
Tier 3: Exact pure-Python fallback (when neither Rust DLL nor NumPy is available).
"""
from __future__ import annotations

import ctypes
import math
import os
import struct
import tempfile
from pathlib import Path
from typing import Any, Sequence

try:
    import numpy as _np  # type: ignore
except Exception:  # pragma: no cover - optional runtime
    _np = None  # type: ignore

_LIB_CACHE: ctypes.CDLL | None = None
_LIB_PROBED: bool = False
_LIB_PATH: Path | None = None


def resolve_native_dsp_lib(*, explicit_path: str | Path | None = None) -> Path | None:
    """Locate a compiled `muse_native_dsp` shared library without invoking rustc."""
    lib_name = (
        "muse_native_dsp.dll"
        if os.name == "nt"
        else ("libmuse_native_dsp.dylib" if os.uname().sysname == "Darwin" else "libmuse_native_dsp.so")
    )
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    env_override = os.environ.get("MUSE_NATIVE_DSP_LIB", "").strip()
    if env_override:
        candidates.append(Path(env_override))
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if target_dir:
        candidates.append(Path(target_dir) / "release" / lib_name)
        candidates.append(Path(target_dir) / "debug" / lib_name)
    temp_target = Path(tempfile.gettempdir()) / "muse-cargo-target"
    candidates.append(temp_target / "release" / lib_name)
    candidates.append(temp_target / "debug" / lib_name)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "crates" / "muse-native-dsp" / "target" / "release" / lib_name)
    candidates.append(project_root / "crates" / "muse-native-dsp" / "target" / "debug" / lib_name)

    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                return cand.resolve()
        except OSError:
            continue
    return None


def _load_native_lib() -> ctypes.CDLL | None:
    global _LIB_CACHE, _LIB_PROBED, _LIB_PATH
    if _LIB_PROBED:
        return _LIB_CACHE
    _LIB_PROBED = True
    if os.environ.get("MUSE_DISABLE_NATIVE_DSP", "").strip().lower() in ("1", "true", "yes"):
        return None
    path = resolve_native_dsp_lib()
    if path is None:
        return None
    try:
        lib = ctypes.CDLL(str(path))
        lib.muse_shape_and_encode_pcm16_f32.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_shape_and_encode_pcm16_f32.restype = ctypes.c_size_t

        lib.muse_shape_and_encode_pcm16_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_shape_and_encode_pcm16_f64.restype = ctypes.c_size_t

        lib.muse_trim_and_normalize_pcm16_f32.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_trim_and_normalize_pcm16_f32.restype = ctypes.c_size_t

        lib.muse_trim_and_normalize_pcm16_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_trim_and_normalize_pcm16_f64.restype = ctypes.c_size_t

        lib.muse_encode_stereo_panned_pcm16.argtypes = [
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_encode_stereo_panned_pcm16.restype = ctypes.c_size_t

        lib.muse_detect_adaptive_scene_cuts_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int32),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
        ]
        lib.muse_detect_adaptive_scene_cuts_f64.restype = ctypes.c_size_t

        if hasattr(lib, "muse_biquad_f64"):
            lib.muse_biquad_f64.argtypes = [
                ctypes.POINTER(ctypes.c_double),
                ctypes.c_size_t,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.POINTER(ctypes.c_double),
            ]
            lib.muse_biquad_f64.restype = ctypes.c_size_t

        if hasattr(lib, "muse_ebu_r128_integrated_lufs_f64"):
            lib.muse_ebu_r128_integrated_lufs_f64.argtypes = [
                ctypes.POINTER(ctypes.POINTER(ctypes.c_double)),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_double),
                ctypes.POINTER(ctypes.c_double),
            ]
            lib.muse_ebu_r128_integrated_lufs_f64.restype = ctypes.c_int

        if hasattr(lib, "muse_compute_energy_mask_i16"):
            lib.muse_compute_energy_mask_i16.argtypes = [
                ctypes.POINTER(ctypes.c_int16),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_double,
                ctypes.POINTER(ctypes.c_uint8),
                ctypes.c_size_t,
            ]
            lib.muse_compute_energy_mask_i16.restype = ctypes.c_size_t

        _LIB_CACHE = lib
        _LIB_PATH = path
        return lib
    except OSError:
        return None


def _selected_dsp_backend() -> str:
    val = os.environ.get("MUSE_DSP_BACKEND", "auto").strip().lower()
    if val in ("auto", "fascon", "rust", "numpy", "python"):
        return val
    return "auto"


def _fascon_module():
    try:
        from . import fascon_dsp
        return fascon_dsp
    except Exception:
        return None


def native_dsp_backend_info() -> dict[str, Any]:
    """Return active acceleration tier metadata for diagnostics and benchmarks."""
    lib = _load_native_lib()
    fmod = _fascon_module()
    finfo = fmod.fascon_dsp_backend_info() if fmod is not None else {"available": False, "fascon_lib": None}
    backend = _selected_dsp_backend()
    if lib is not None and _np is not None:
        return {
            "tier": "rust_cdylib",
            "rust_lib": str(_LIB_PATH),
            "fascon_available": bool(finfo.get("available")),
            "fascon_lib": finfo.get("fascon_lib"),
            "dsp_backend": backend,
            "numpy": True,
        }
    if finfo.get("available") and _np is not None:
        return {
            "tier": "fascon_cdylib",
            "rust_lib": None,
            "fascon_available": True,
            "fascon_lib": finfo.get("fascon_lib"),
            "dsp_backend": backend,
            "numpy": True,
        }
    if _np is not None:
        return {
            "tier": "numpy",
            "rust_lib": None,
            "fascon_available": False,
            "fascon_lib": None,
            "dsp_backend": backend,
            "numpy": True,
        }
    return {
        "tier": "python",
        "rust_lib": None,
        "fascon_available": False,
        "fascon_lib": None,
        "dsp_backend": backend,
        "numpy": False,
    }


def shape_and_encode_pcm16_fast(
    samples: Sequence[float] | Any,
    sample_rate: int,
    *,
    silence_threshold: float = 0.0020,
    lead_pad_ms: int = 28,
    tail_pad_ms: int = 48,
    target_rms_dbfs: float = -18.5,
    gain_db: float = 0.0,
    soft_knee: float = 0.78,
    ceiling: float = 0.89,
    fade_in_ms: int = 8,
    fade_out_ms: int = 12,
) -> bytes | None:
    """Accelerated RMS-anchored expressive dynamic shaping -> 16-bit LE PCM.

    Returns `None` only when neither Rust DLL nor NumPy is available so the caller
    can seamlessly run its pure-Python fallback.
    """
    if _np is None:
        return None
    if sample_rate <= 0:
        return b""

    if isinstance(samples, _np.ndarray):
        arr = _np.ascontiguousarray(samples.reshape(-1))
        if arr.dtype not in (_np.float32, _np.float64):
            arr = _np.ascontiguousarray(arr, dtype=_np.float64)
    else:
        arr = _np.asarray(samples, dtype=_np.float64).reshape(-1)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)

    n = int(arr.size)
    if n == 0:
        return b""

    # Tier 1A: Unified Fascon v1.0.0 Native Core (when selected or auto-preferred)
    backend = _selected_dsp_backend()
    if backend in ("auto", "fascon"):
        fmod = _fascon_module()
        if fmod is not None and hasattr(fmod, "shape_and_encode_pcm16_fascon"):
            res = fmod.shape_and_encode_pcm16_fascon(
                arr,
                sample_rate,
                silence_threshold=silence_threshold,
                lead_pad_ms=lead_pad_ms,
                tail_pad_ms=tail_pad_ms,
                target_rms_dbfs=target_rms_dbfs,
                gain_db=gain_db,
                soft_knee=soft_knee,
                ceiling=ceiling,
                fade_in_ms=fade_in_ms,
                fade_out_ms=fade_out_ms,
            )
            if res is not None:
                return res

    # Tier 1B: Native Rust DLL (zero-copy buffer)
    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is not None:
        out_buf = _np.empty(n, dtype="<i2")
        if arr.dtype == _np.float32:
            m = lib.muse_shape_and_encode_pcm16_f32(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                n,
                int(sample_rate),
                float(silence_threshold),
                int(lead_pad_ms),
                int(tail_pad_ms),
                float(target_rms_dbfs),
                float(gain_db),
                float(soft_knee),
                float(ceiling),
                int(fade_in_ms),
                int(fade_out_ms),
                out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
                n,
            )
        else:
            m = lib.muse_shape_and_encode_pcm16_f64(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                n,
                int(sample_rate),
                float(silence_threshold),
                int(lead_pad_ms),
                int(tail_pad_ms),
                float(target_rms_dbfs),
                float(gain_db),
                float(soft_knee),
                float(ceiling),
                int(fade_in_ms),
                int(fade_out_ms),
                out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
                n,
            )
        return out_buf[: int(m)].tobytes() if m > 0 else b""

    # Tier 2: Vectorized NumPy
    arr64 = arr.astype(_np.float64, copy=False)
    nz = _np.flatnonzero(_np.abs(arr64) >= float(silence_threshold))
    if nz.size == 0:
        trimmed = arr64.copy()
    else:
        first = int(nz[0])
        last = int(nz[-1])
        lead = int(round(sample_rate * (max(0, lead_pad_ms) / 1000.0)))
        tail = int(round(sample_rate * (max(0, tail_pad_ms) / 1000.0)))
        start = max(0, first - lead)
        end = min(n, last + 1 + tail)
        trimmed = arr64[start:end].copy()

    m = int(trimmed.size)
    if m == 0:
        return b""

    active = trimmed[_np.abs(trimmed) >= 0.008]
    if active.size > 0:
        rms = float(_np.sqrt(_np.mean(active * active)))
    else:
        rms = float(_np.sqrt(_np.mean(trimmed * trimmed)))
    target_rms = math.pow(10.0, (float(target_rms_dbfs) + float(gain_db)) / 20.0)
    scale = (target_rms / rms) if rms > 1e-4 else 1.0
    scale = max(0.35, min(3.2, scale))

    knee = max(0.5, min(0.88, float(soft_knee)))
    ceil_val = max(knee + 0.02, min(0.96, float(ceiling)))
    headroom = ceil_val - knee

    v = trimmed * scale
    av = _np.abs(v)
    over = av > knee
    if _np.any(over):
        shaped = knee + headroom * _np.tanh((av[over] - knee) / headroom)
        v[over] = _np.where(v[over] >= 0.0, shaped, -shaped)

    fade_in_n = min(m // 3, int(round(sample_rate * (max(0, fade_in_ms) / 1000.0))))
    fade_out_n = min(m // 3, int(round(sample_rate * (max(0, fade_out_ms) / 1000.0))))
    if fade_in_n > 1:
        idx = _np.arange(fade_in_n, dtype=_np.float64)
        v[:fade_in_n] *= 0.5 * (1.0 - _np.cos(math.pi * idx / float(fade_in_n)))
    if fade_out_n > 1:
        rem = _np.arange(fade_out_n - 1, -1, -1, dtype=_np.float64)
        v[m - fade_out_n :] *= 0.5 * (1.0 - _np.cos(math.pi * rem / float(fade_out_n)))

    _np.clip(v, -1.0, 1.0, out=v)
    return _np.rint(v * 32767.0).astype("<i2").tobytes()


def trim_and_normalize_pcm16_fast(
    samples: Sequence[float] | Any,
    sample_rate: int,
    *,
    silence_threshold: float = 0.0025,
    lead_pad_ms: int = 35,
    tail_pad_ms: int = 55,
    target_peak: float = 0.85,
) -> bytes | None:
    """Accelerated silence trim + gentle peak normalization -> 16-bit LE PCM."""
    if _np is None:
        return None
    if sample_rate <= 0:
        return b""

    if isinstance(samples, _np.ndarray):
        arr = _np.ascontiguousarray(samples.reshape(-1))
        if arr.dtype not in (_np.float32, _np.float64):
            arr = _np.ascontiguousarray(arr, dtype=_np.float64)
    else:
        arr = _np.asarray(samples, dtype=_np.float64).reshape(-1)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)

    n = int(arr.size)
    if n == 0:
        return b""

    backend = _selected_dsp_backend()
    if backend in ("auto", "fascon"):
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.trim_and_normalize_pcm16_fascon(
                arr,
                sample_rate,
                silence_threshold=silence_threshold,
                lead_pad_ms=lead_pad_ms,
                tail_pad_ms=tail_pad_ms,
                target_peak=target_peak,
            )
            if res is not None:
                return res

    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is not None:
        out_buf = _np.empty(n, dtype="<i2")
        if arr.dtype == _np.float32:
            m = lib.muse_trim_and_normalize_pcm16_f32(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                n,
                int(sample_rate),
                float(silence_threshold),
                int(lead_pad_ms),
                int(tail_pad_ms),
                float(target_peak),
                out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
                n,
            )
        else:
            m = lib.muse_trim_and_normalize_pcm16_f64(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                n,
                int(sample_rate),
                float(silence_threshold),
                int(lead_pad_ms),
                int(tail_pad_ms),
                float(target_peak),
                out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
                n,
            )
        return out_buf[: int(m)].tobytes() if m > 0 else b""

    arr64 = arr.astype(_np.float64, copy=False)
    nz = _np.flatnonzero(_np.abs(arr64) >= float(silence_threshold))
    if nz.size == 0:
        trimmed = arr64
    else:
        first = int(nz[0])
        last = int(nz[-1])
        lead = int(round(sample_rate * (max(0, lead_pad_ms) / 1000.0)))
        tail = int(round(sample_rate * (max(0, tail_pad_ms) / 1000.0)))
        trimmed = arr64[max(0, first - lead) : min(n, last + 1 + tail)]
    if trimmed.size == 0:
        return b""
    peak = float(_np.max(_np.abs(trimmed)))
    scale = (float(target_peak) / peak) if peak > 0.02 else 1.0
    scaled = _np.clip(trimmed * scale, -1.0, 1.0)
    return _np.rint(scaled * 32767.0).astype("<i2").tobytes()


def encode_stereo_panned_pcm16_fast(mono_pcm16: bytes, *, pan: float = 0.0) -> bytes | None:
    """Accelerated constant-power mono->stereo 16-bit LE PCM up-mix."""
    if _np is None:
        return None
    n_samples = len(mono_pcm16) // 2
    if n_samples == 0:
        return b""

    mono_arr = _np.frombuffer(mono_pcm16, dtype="<i2", count=n_samples)
    backend = _selected_dsp_backend()
    if backend in ("auto", "fascon"):
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.encode_stereo_panned_pcm16_fascon(mono_pcm16, pan=pan)
            if res is not None:
                return res

    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is not None:
        if not mono_arr.flags["C_CONTIGUOUS"]:
            mono_arr = _np.ascontiguousarray(mono_arr, dtype="<i2")
        out_buf = _np.empty(n_samples * 2, dtype="<i2")
        written = lib.muse_encode_stereo_panned_pcm16(
            mono_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            n_samples,
            float(pan),
            out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            n_samples * 2,
        )
        return out_buf[: int(written) * 2].tobytes() if written > 0 else b""

    clamped_pan = max(-0.85, min(0.85, float(pan)))
    theta = (clamped_pan + 1.0) * (math.pi / 4.0)
    gain_l = math.cos(theta) * math.sqrt(2.0)
    gain_r = math.sin(theta) * math.sqrt(2.0)
    mf = mono_arr.astype(_np.float64)
    stereo = _np.empty((n_samples, 2), dtype="<i2")
    stereo[:, 0] = _np.clip(_np.rint(mf * gain_l), -32767.0, 32767.0).astype("<i2")
    stereo[:, 1] = _np.clip(_np.rint(mf * gain_r), -32767.0, 32767.0).astype("<i2")
    return stereo.tobytes()


def detect_adaptive_scene_cuts_fast(
    frame_scores: Sequence[float],
    *,
    fps: float = 24.0,
    adaptive_ratio: float = 3.0,
    min_content_val: float = 12.0,
    window_width: int = 3,
    min_scene_seconds: float = 0.6,
) -> list[dict[str, float | int]] | None:
    """Accelerated adaptive rolling-average scene cut detector."""
    if _np is None:
        return None
    backend = _selected_dsp_backend()
    if backend == "fascon":
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.detect_adaptive_scene_cuts_fascon(
                frame_scores,
                fps=fps,
                adaptive_ratio=adaptive_ratio,
                min_content_val=min_content_val,
                window_width=window_width,
                min_scene_seconds=min_scene_seconds,
            )
            if res is not None:
                return res
    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is None:
        if backend == "auto":
            fmod = _fascon_module()
            if fmod is not None:
                return fmod.detect_adaptive_scene_cuts_fascon(
                    frame_scores,
                    fps=fps,
                    adaptive_ratio=adaptive_ratio,
                    min_content_val=min_content_val,
                    window_width=window_width,
                    min_scene_seconds=min_scene_seconds,
                )
        return None
    if isinstance(frame_scores, _np.ndarray):
        arr = _np.ascontiguousarray(frame_scores, dtype=_np.float64).reshape(-1)
    else:
        arr = _np.asarray(frame_scores, dtype=_np.float64).reshape(-1)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)
    n = int(arr.size)
    if n == 0:
        return []
    rate = 1.0 if fps < 1.0 else float(fps)
    w = 1 if window_width < 1 else int(window_width)
    min_gap_frames = max(1, int(round(float(min_scene_seconds) * rate)))
    max_cuts = (n // min_gap_frames) + 2

    out_frames = _np.empty(max_cuts, dtype=_np.int32)
    out_scores = _np.empty(max_cuts, dtype=_np.float64)
    out_ratios = _np.empty(max_cuts, dtype=_np.float64)

    count = int(
        lib.muse_detect_adaptive_scene_cuts_f64(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            n,
            float(adaptive_ratio),
            float(min_content_val),
            w,
            min_gap_frames,
            out_frames.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
            out_scores.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            out_ratios.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            max_cuts,
        )
    )
    if count <= 0:
        return []
    frames_list = out_frames[:count].tolist()
    scores_list = out_scores[:count].tolist()
    ratios_list = out_ratios[:count].tolist()
    return [
        {
            "frame": idx,
            "time_seconds": round(idx / rate, 3),
            "content_score": round(val, 3),
            "adaptive_ratio": round(ratio, 3),
        }
        for idx, val, ratio in zip(frames_list, scores_list, ratios_list)
    ]


def biquad_filter_fast(
    samples: Sequence[float] | Any,
    b: Sequence[float],
    a: Sequence[float],
) -> list[float] | None:
    """Native Fascon/Rust f64 biquad IIR filter; returns None when DLL/NumPy unavailable."""
    if _np is None:
        return None
    backend = _selected_dsp_backend()
    if backend in ("auto", "fascon"):
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.biquad_filter_fascon(samples, b, a)
            if res is not None:
                return res
    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is None or not hasattr(lib, "muse_biquad_f64"):
        return None
    arr = _np.ascontiguousarray(samples, dtype=_np.float64).reshape(-1)
    n = int(arr.size)
    if n == 0:
        return []
    out = _np.empty(n, dtype=_np.float64)
    written = int(
        lib.muse_biquad_f64(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            n,
            float(b[0]),
            float(b[1]),
            float(b[2]),
            float(a[1]),
            float(a[2]),
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        )
    )
    return out[:written].tolist() if written == n else None


def ebu_r128_integrated_lufs_fast(
    channels: Sequence[Sequence[float] | Any],
    fs: int,
    *,
    weights: Sequence[float] | None = None,
) -> float | None:
    """Native Fascon/Rust ITU-R BS.1770-4 / EBU R128 integrated loudness (returns None if unavailable)."""
    if _np is None:
        return None
    backend = _selected_dsp_backend()
    if backend in ("auto", "fascon"):
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.ebu_r128_integrated_lufs_fascon(channels, fs, weights=weights)
            if res is not None:
                return res
    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is None or not hasattr(lib, "muse_ebu_r128_integrated_lufs_f64"):
        return None
    n_ch = len(channels)
    if n_ch == 0 or fs < 8000:
        return None
    ch_arrays = [_np.ascontiguousarray(ch, dtype=_np.float64).reshape(-1) for ch in channels]
    n_samples = int(ch_arrays[0].size)
    if any(int(a.size) != n_samples for a in ch_arrays):
        return None
    block = int(0.4 * fs)
    if n_samples < block:
        return None
    ptr_array_type = ctypes.POINTER(ctypes.c_double) * n_ch
    ch_ptrs = ptr_array_type(*(a.ctypes.data_as(ctypes.POINTER(ctypes.c_double)) for a in ch_arrays))
    w_arr = (
        _np.ascontiguousarray(weights, dtype=_np.float64).reshape(-1)
        if weights is not None
        else _np.ones(n_ch, dtype=_np.float64)
    )
    if int(w_arr.size) < n_ch:
        return None
    out_lufs = ctypes.c_double(0.0)
    rc = int(
        lib.muse_ebu_r128_integrated_lufs_f64(
            ch_ptrs,
            n_ch,
            n_samples,
            int(fs),
            w_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            ctypes.byref(out_lufs),
        )
    )
    if rc != 0:
        return None
    val = float(out_lufs.value)
    return round(val, 2) if math.isfinite(val) else -math.inf


def compute_energy_mask_i16_fast(
    raw_pcm_bytes: bytes | bytearray | memoryview,
    samples_per_win: int,
    thresh_sq: float,
) -> list[bool] | None:
    """Zero-copy Rust/Fascon i16 RMS window energy mask (returns None if unavailable)."""
    if _np is None or samples_per_win <= 0:
        return None
    backend = _selected_dsp_backend()
    if backend == "fascon":
        fmod = _fascon_module()
        if fmod is not None:
            res = fmod.compute_energy_mask_i16_fascon(raw_pcm_bytes, samples_per_win, thresh_sq)
            if res is not None:
                return res
    lib = _load_native_lib() if backend in ("auto", "rust", "fascon") else None
    if lib is None or not hasattr(lib, "muse_compute_energy_mask_i16"):
        if backend == "auto":
            fmod = _fascon_module()
            if fmod is not None:
                return fmod.compute_energy_mask_i16_fascon(raw_pcm_bytes, samples_per_win, thresh_sq)
        return None
    total_samples = len(raw_pcm_bytes) // 2
    if total_samples <= 0:
        return []
    arr = _np.frombuffer(raw_pcm_bytes, dtype="<i2", count=total_samples)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = _np.ascontiguousarray(arr)
    needed = (total_samples // samples_per_win) + (1 if (total_samples % samples_per_win) else 0)
    out = _np.empty(needed, dtype=_np.uint8)
    written = int(
        lib.muse_compute_energy_mask_i16(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            total_samples,
            int(samples_per_win),
            float(thresh_sq),
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            needed,
        )
    )
    return [bool(v) for v in out[:written].tolist()] if written == needed else None
