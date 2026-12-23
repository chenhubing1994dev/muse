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

        if hasattr(lib, "muse_simhash64_utf8"):
            lib.muse_simhash64_utf8.argtypes = [
                ctypes.c_char_p,
                ctypes.c_size_t,
            ]
            lib.muse_simhash64_utf8.restype = ctypes.c_uint64

        if hasattr(lib, "muse_hamming_cluster_u64"):
            lib.muse_hamming_cluster_u64.argtypes = [
                ctypes.POINTER(ctypes.c_uint64),
                ctypes.c_size_t,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_int32),
            ]
            lib.muse_hamming_cluster_u64.restype = ctypes.c_size_t

        if hasattr(lib, "muse_cosine_topk_f32"):
            lib.muse_cosine_topk_f32.argtypes = [
                ctypes.POINTER(ctypes.c_float),
                ctypes.POINTER(ctypes.c_float),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_float),
            ]
            lib.muse_cosine_topk_f32.restype = ctypes.c_size_t

        if hasattr(lib, "muse_render_editorial_backdrop_rgb"):
            lib.muse_render_editorial_backdrop_rgb.argtypes = [
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_uint8),
                ctypes.c_size_t,
            ]
            lib.muse_render_editorial_backdrop_rgb.restype = ctypes.c_size_t

        if hasattr(lib, "muse_monte_carlo_profit_sweep"):
            lib.muse_monte_carlo_profit_sweep.argtypes = [
                ctypes.c_size_t,
                ctypes.c_uint64,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
                ctypes.POINTER(ctypes.c_double),
            ]
            lib.muse_monte_carlo_profit_sweep.restype = ctypes.c_int

        if hasattr(lib, "muse_audio_envelope_i16"):
            lib.muse_audio_envelope_i16.argtypes = [
                ctypes.POINTER(ctypes.c_int16),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_float),
                ctypes.POINTER(ctypes.c_float),
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double),
            ]
            lib.muse_audio_envelope_i16.restype = ctypes.c_size_t

        if hasattr(lib, "muse_luma_stats_u8"):
            lib.muse_luma_stats_u8.argtypes = [
                ctypes.POINTER(ctypes.c_uint8),
                ctypes.c_size_t,
                ctypes.c_uint8,
                ctypes.c_uint8,
                ctypes.POINTER(ctypes.c_double),
            ]
            lib.muse_luma_stats_u8.restype = ctypes.c_int32

        if hasattr(lib, "muse_energy_peak_windows"):
            lib.muse_energy_peak_windows.argtypes = [
                ctypes.POINTER(ctypes.c_float),
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.POINTER(ctypes.c_float),
            ]
            lib.muse_energy_peak_windows.restype = ctypes.c_size_t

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


# ---------------------------------------------------------------------------
# Next-Gen High-Throughput Native Wrappers (SimHash64/POPCNT, SIMD Cosine,
# Dual-Spotlight Backdrop, and Monte Carlo Unit-Economics Simulator)
# ---------------------------------------------------------------------------


def _splitmix64_py(z: int) -> int:
    z = (z + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return (z ^ (z >> 31)) & 0xFFFFFFFFFFFFFFFF


def simhash64_fast(text: str) -> int:
    """Compute a 64-bit UTF-8 + CJK 3-shingle SimHash via native Rust cdylib or exact Python fallback."""
    if not text:
        return 0
    raw = text.encode("utf-8", errors="ignore")
    if not raw:
        return 0
    lib = _load_native_lib() if _selected_dsp_backend() in ("auto", "rust", "fascon") else None
    if lib is not None and hasattr(lib, "muse_simhash64_utf8"):
        return int(lib.muse_simhash64_utf8(raw, len(raw)))

    weights = [0] * 64
    ring = [0, 0, 0]
    count = 0
    for ch in text:
        if ch.isspace() or (ch.isascii() and not ch.isalnum()):
            continue
        cp = ord(ch.lower()) if ch.isascii() else ord(ch)
        ring[0], ring[1], ring[2] = ring[1], ring[2], cp
        count += 1
        if count >= 3:
            seed = ((ring[0] << 42) ^ (ring[1] << 21) ^ ring[2]) & 0xFFFFFFFFFFFFFFFF
        else:
            seed = (cp * 0x517CC1B727220A95) & 0xFFFFFFFFFFFFFFFF
        h = _splitmix64_py(seed)
        for bit in range(64):
            weights[bit] += 1 if ((h >> bit) & 1) else -1
    if count == 0:
        return 0
    sig = 0
    for bit, w in enumerate(weights):
        if w > 0:
            sig |= 1 << bit
    return sig


def cluster_texts_simhash_fast(
    texts: Sequence[str],
    *,
    max_hamming_distance: int = 10,
) -> tuple[list[int], list[int], str]:
    """Cluster near-duplicate texts in O(N*K) using Rust SimHash64 + hardware POPCNT.

    Returns ``(cluster_ids, hashes, backend_used)``.
    """
    n = len(texts)
    if n == 0:
        return [], [], "empty"
    hashes = [simhash64_fast(t) for t in texts]
    max_d = max(0, min(64, int(max_hamming_distance)))
    lib = _load_native_lib() if _selected_dsp_backend() in ("auto", "rust", "fascon") else None
    if lib is not None and _np is not None and hasattr(lib, "muse_hamming_cluster_u64"):
        h_arr = _np.asarray(hashes, dtype=_np.uint64)
        out_ids = _np.empty(n, dtype=_np.int32)
        lib.muse_hamming_cluster_u64(
            h_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
            n,
            ctypes.c_uint32(max_d),
            out_ids.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
        )
        return out_ids.tolist(), hashes, "rust_cdylib"

    centroids: list[int] = []
    cluster_ids: list[int] = []
    for h in hashes:
        assigned = -1
        for c_idx, cent in enumerate(centroids):
            if (h ^ cent).bit_count() <= max_d:
                assigned = c_idx
                break
        if assigned < 0:
            assigned = len(centroids)
            centroids.append(h)
        cluster_ids.append(assigned)
    return cluster_ids, hashes, "python_popcnt"


def cosine_scores_f32_fast(
    query: Sequence[float] | Any,
    matrix: Sequence[Sequence[float]] | Any,
) -> tuple[list[float], str]:
    """Compute batch cosine similarities via 8-lane unrolled Rust SIMD kernel or NumPy/Python."""
    if _np is not None:
        q_arr = _np.ascontiguousarray(query, dtype=_np.float32).reshape(-1)
        m_arr = _np.ascontiguousarray(matrix, dtype=_np.float32)
        if m_arr.ndim == 1:
            m_arr = m_arr.reshape(1, -1)
        n_rows, dim = int(m_arr.shape[0]), int(m_arr.shape[1])
        if n_rows == 0 or dim == 0 or int(q_arr.size) != dim:
            return [], "empty"
        lib = _load_native_lib() if _selected_dsp_backend() in ("auto", "rust", "fascon") else None
        if lib is not None and hasattr(lib, "muse_cosine_topk_f32"):
            out = _np.empty(n_rows, dtype=_np.float32)
            written = int(
                lib.muse_cosine_topk_f32(
                    q_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                    m_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                    n_rows,
                    dim,
                    out.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                )
            )
            if written == n_rows:
                return [float(x) for x in out.tolist()], "rust_cdylib"
        qn = float(_np.linalg.norm(q_arr))
        if qn <= 1e-12:
            return [0.0] * n_rows, "numpy"
        rn = _np.linalg.norm(m_arr, axis=1)
        dots = m_arr @ q_arr
        scores = _np.where(rn > 1e-12, dots / (rn * qn), 0.0)
        return [float(x) for x in scores.tolist()], "numpy"

    q_list = [float(x) for x in query]
    qn = math.sqrt(sum(x * x for x in q_list))
    if qn <= 1e-12:
        return [0.0 for _ in matrix], "python"
    out_py: list[float] = []
    for row in matrix:
        r_list = [float(x) for x in row]
        rn = math.sqrt(sum(x * x for x in r_list))
        dot = sum(a * b for a, b in zip(q_list, r_list))
        out_py.append(dot / (qn * rn) if rn > 1e-12 else 0.0)
    return out_py, "python"


def render_editorial_backdrop_rgb_fast(
    width: int,
    height: int,
    accent_rgb: tuple[int, int, int],
    *,
    secondary_rgb: tuple[int, int, int] = (56, 108, 178),
    grid_step: int = 56,
) -> bytes | None:
    """Render a dual-spotlight + hairline-grid + vignette RGB backdrop in one Rust pass."""
    w, h = int(width), int(height)
    if w <= 0 or h <= 0 or _np is None:
        return None
    lib = _load_native_lib() if _selected_dsp_backend() in ("auto", "rust", "fascon") else None
    if lib is None or not hasattr(lib, "muse_render_editorial_backdrop_rgb"):
        return None
    needed = w * h * 3
    buf = _np.empty(needed, dtype=_np.uint8)
    written = int(
        lib.muse_render_editorial_backdrop_rgb(
            w,
            h,
            int(max(0, min(255, accent_rgb[0]))),
            int(max(0, min(255, accent_rgb[1]))),
            int(max(0, min(255, accent_rgb[2]))),
            int(max(0, min(255, secondary_rgb[0]))),
            int(max(0, min(255, secondary_rgb[1]))),
            int(max(0, min(255, secondary_rgb[2]))),
            max(0, int(grid_step)),
            buf.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            needed,
        )
    )
    return buf.tobytes() if written == needed else None


def monte_carlo_profit_sweep_fast(
    *,
    trials: int = 10_000,
    seed: int = 20261220,
    price: float,
    unit_cost: float,
    fixed_cost: float,
    base_traffic: float,
    conv_mean: float = 0.025,
    conv_std: float = 0.008,
    refund_rate: float = 0.04,
    cac_per_visitor: float = 0.0,
    hours_invested: float = 12.0,
    target_profit: float = 1000.0,
) -> dict[str, Any]:
    """Run a 10,000+ trial Monte Carlo unit-economics & hourly-yield simulation via Rust Xoshiro256**."""
    n = max(64, min(250_000, int(trials)))
    lib = _load_native_lib() if _selected_dsp_backend() in ("auto", "rust", "fascon") else None
    if lib is not None and hasattr(lib, "muse_monte_carlo_profit_sweep"):
        out = (ctypes.c_double * 8)()
        rc = int(
            lib.muse_monte_carlo_profit_sweep(
                n,
                ctypes.c_uint64(int(seed) & 0xFFFFFFFFFFFFFFFF),
                float(price),
                float(unit_cost),
                float(fixed_cost),
                float(base_traffic),
                float(conv_mean),
                float(conv_std),
                float(refund_rate),
                float(cac_per_visitor),
                float(hours_invested),
                float(target_profit),
                out,
            )
        )
        if rc == 0:
            return {
                "trials": n,
                "backend": "rust_cdylib",
                "epistemic_status": "SIMULATION_NOT_FORECAST",
                "mean_net_profit": round(float(out[0]), 2),
                "std_net_profit": round(float(out[1]), 2),
                "p10_net_profit": round(float(out[2]), 2),
                "p50_net_profit": round(float(out[3]), 2),
                "p90_net_profit": round(float(out[4]), 2),
                "prob_profitable": round(float(out[5]), 4),
                "prob_target_hit": round(float(out[6]), 4),
                "expected_hourly_yield": round(float(out[7]), 2),
            }

    import random

    rng = random.Random(int(seed))
    profits: list[float] = []
    safe_hours = max(0.25, float(hours_invested))
    net_margin = float(price) * (1.0 - max(0.0, min(0.95, float(refund_rate)))) - float(unit_cost)
    for _ in range(n):
        visitors = max(0.0, float(base_traffic) * max(0.25, min(2.8, 1.0 + 0.22 * rng.gauss(0.0, 1.0))))
        conv = max(0.0005, min(0.65, float(conv_mean) + float(conv_std) * rng.gauss(0.0, 1.0)))
        buyers = round(visitors * conv)
        net = buyers * net_margin - float(fixed_cost) - visitors * max(0.0, float(cac_per_visitor))
        profits.append(net)
    profits.sort()
    mean_p = sum(profits) / n
    var_p = sum((x - mean_p) ** 2 for x in profits) / n
    return {
        "trials": n,
        "backend": "python_fallback",
        "epistemic_status": "SIMULATION_NOT_FORECAST",
        "mean_net_profit": round(mean_p, 2),
        "std_net_profit": round(math.sqrt(max(0.0, var_p)), 2),
        "p10_net_profit": round(profits[(n * 10) // 100], 2),
        "p50_net_profit": round(profits[n // 2], 2),
        "p90_net_profit": round(profits[(n * 90) // 100], 2),
        "prob_profitable": round(sum(1 for x in profits if x > 0.0) / n, 4),
        "prob_target_hit": round(sum(1 for x in profits if x >= float(target_profit)) / n, 4),
        "expected_hourly_yield": round(mean_p / safe_hours, 2),
    }


def compute_audio_envelope_i16_fast(
    raw_pcm_bytes: bytes | bytearray | memoryview,
    samples_per_win: int,
    *,
    silence_threshold_dbfs: float = -42.0,
    min_silence_windows: int = 1,
) -> dict[str, Any]:
    """Compute per-window RMS/peak dBFS, p10 noise floor, and silence runs over PCM16.

    Uses the zero-dependency Rust `muse_audio_envelope_i16` kernel when loaded,
    with an exact pure-Python fallback so callers never fail on missing binaries.
    """
    if samples_per_win <= 0:
        raise ValueError("samples_per_win must be positive")
    total_samples = len(raw_pcm_bytes) // 2
    if total_samples <= 0:
        return {
            "window_rms_dbfs": [],
            "window_peak_dbfs": [],
            "noise_floor_dbfs": -120.0,
            "silence_runs": [],
            "backend": "empty",
        }

    rms_vals: list[float] | None = None
    peak_vals: list[float] | None = None
    noise_floor = -120.0
    backend = "python"

    lib = _load_native_lib() if (_np is not None and _selected_dsp_backend() in ("auto", "rust", "fascon")) else None
    if lib is not None and hasattr(lib, "muse_audio_envelope_i16") and _np is not None:
        arr = _np.frombuffer(raw_pcm_bytes, dtype="<i2", count=total_samples)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)
        needed = (total_samples // samples_per_win) + (1 if (total_samples % samples_per_win) else 0)
        out_rms = _np.empty(needed, dtype=_np.float32)
        out_peak = _np.empty(needed, dtype=_np.float32)
        nf_c = ctypes.c_double(-120.0)
        written = int(
            lib.muse_audio_envelope_i16(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
                total_samples,
                int(samples_per_win),
                out_rms.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                out_peak.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                needed,
                ctypes.byref(nf_c),
            )
        )
        if written == needed:
            rms_vals = [round(float(v), 3) for v in out_rms[:written].tolist()]
            peak_vals = [round(float(v), 3) for v in out_peak[:written].tolist()]
            noise_floor = round(float(nf_c.value), 3)
            backend = "rust"

    if rms_vals is None or peak_vals is None:
        import array as _array

        pcm = _array.array("h")
        pcm.frombytes(bytes(raw_pcm_bytes[: total_samples * 2]))
        inv_fs = 1.0 / 32768.0
        rms_vals = []
        peak_vals = []
        for start in range(0, total_samples, samples_per_win):
            chunk = pcm[start : start + samples_per_win]
            if not chunk:
                continue
            sum_sq = 0.0
            max_abs = 0
            for s in chunk:
                av = -s if s < 0 else s
                if av > max_abs:
                    max_abs = av
                vf = s * inv_fs
                sum_sq += vf * vf
            rms = math.sqrt(sum_sq / len(chunk))
            peak = max_abs * inv_fs
            r_db = -120.0 if rms <= 1e-6 else max(-120.0, 20.0 * math.log10(rms))
            p_db = -120.0 if peak <= 1e-6 else max(-120.0, 20.0 * math.log10(peak))
            rms_vals.append(round(r_db, 3))
            peak_vals.append(round(p_db, 3))
        s_sorted = sorted(rms_vals)
        noise_floor = round(s_sorted[(len(s_sorted) * 10) // 100], 3)

    silence_runs: list[dict[str, int]] = []
    min_run = max(1, int(min_silence_windows))
    run_start: int | None = None
    for idx, r_db in enumerate(rms_vals):
        if r_db <= silence_threshold_dbfs:
            if run_start is None:
                run_start = idx
        elif run_start is not None:
            if idx - run_start >= min_run:
                silence_runs.append({"start_window": run_start, "end_window": idx, "window_count": idx - run_start})
            run_start = None
    if run_start is not None and (len(rms_vals) - run_start) >= min_run:
        silence_runs.append({"start_window": run_start, "end_window": len(rms_vals), "window_count": len(rms_vals) - run_start})

    return {
        "window_rms_dbfs": rms_vals,
        "window_peak_dbfs": peak_vals,
        "noise_floor_dbfs": noise_floor,
        "silence_runs": silence_runs,
        "backend": backend,
    }


def compute_luma_stats_u8_fast(
    luma_bytes: bytes | bytearray | memoryview,
    *,
    black_thresh: int = 16,
    white_thresh: int = 235,
) -> dict[str, Any]:
    """Compute Y-plane luminance/contrast/black/overexposure stats for QA frames.

    Uses the zero-dependency Rust histogram kernel `muse_luma_stats_u8` when loaded,
    with an exact pure-Python fallback.
    """
    n = len(luma_bytes)
    if n <= 0:
        return {
            "mean_luma": 0.0,
            "stddev_contrast": 0.0,
            "black_fraction": 0.0,
            "highlight_fraction": 0.0,
            "min_luma": 0,
            "max_luma": 0,
            "backend": "empty",
        }
    bt = max(0, min(255, int(black_thresh)))
    wt = max(0, min(255, int(white_thresh)))
    lib = _load_native_lib() if (_np is not None and _selected_dsp_backend() in ("auto", "rust", "fascon")) else None
    if lib is not None and hasattr(lib, "muse_luma_stats_u8") and _np is not None:
        arr = _np.frombuffer(luma_bytes, dtype=_np.uint8, count=n)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)
        out = (ctypes.c_double * 6)()
        rc = int(
            lib.muse_luma_stats_u8(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
                n,
                bt,
                wt,
                out,
            )
        )
        if rc == 0:
            return {
                "mean_luma": round(float(out[0]), 4),
                "stddev_contrast": round(float(out[1]), 4),
                "black_fraction": round(float(out[2]), 6),
                "highlight_fraction": round(float(out[3]), 6),
                "min_luma": int(out[4]),
                "max_luma": int(out[5]),
                "backend": "rust",
            }

    # Exact pure-Python histogram fallback
    hist = [0] * 256
    for b in luma_bytes:
        hist[b] += 1
    total = 0.0
    total_sq = 0.0
    black_cnt = 0
    white_cnt = 0
    min_v = 255
    max_v = 0
    for val, cnt in enumerate(hist):
        if not cnt:
            continue
        if val < min_v:
            min_v = val
        if val > max_v:
            max_v = val
        if val <= bt:
            black_cnt += cnt
        if val >= wt:
            white_cnt += cnt
        total += val * cnt
        total_sq += val * val * cnt
    mean = total / n
    var = max(0.0, (total_sq / n) - mean * mean)
    return {
        "mean_luma": round(mean, 4),
        "stddev_contrast": round(math.sqrt(var), 4),
        "black_fraction": round(black_cnt / n, 6),
        "highlight_fraction": round(white_cnt / n, 6),
        "min_luma": min_v,
        "max_luma": max_v,
        "backend": "python",
    }


def find_energy_peak_windows_fast(
    rms_dbfs: list[float] | tuple[float, ...],
    win_len: int,
    *,
    top_k: int = 5,
    min_gap: int | None = None,
) -> dict[str, Any]:
    """Find top-K non-overlapping peak-energy sliding windows over RMS dBFS values.

    Uses Rust `muse_energy_peak_windows` when available, with an exact pure-Python fallback.
    """
    n = len(rms_dbfs)
    if n == 0 or win_len <= 0 or win_len > n or top_k <= 0:
        return {"windows": [], "backend": "empty"}
    gap = max(win_len, int(min_gap) if min_gap is not None else win_len)
    k = max(1, int(top_k))

    lib = _load_native_lib() if (_np is not None and _selected_dsp_backend() in ("auto", "rust", "fascon")) else None
    if lib is not None and hasattr(lib, "muse_energy_peak_windows") and _np is not None:
        arr = _np.asarray(rms_dbfs, dtype=_np.float32)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = _np.ascontiguousarray(arr)
        out_starts = (ctypes.c_size_t * k)()
        out_scores = (ctypes.c_float * k)()
        count = int(
            lib.muse_energy_peak_windows(
                arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                n,
                int(win_len),
                int(gap),
                int(k),
                out_starts,
                out_scores,
            )
        )
        return {
            "windows": [
                {"start_idx": int(out_starts[i]), "end_idx": int(out_starts[i]) + int(win_len), "score": round(float(out_scores[i]), 3)}
                for i in range(count)
            ],
            "backend": "rust",
        }

    # Exact pure-Python fallback
    prefix = [0.0]
    for v in rms_dbfs:
        clamped = max(-90.0, min(0.0, float(v)))
        prefix.append(prefix[-1] + (clamped + 90.0) / 90.0)
    cands = [
        (s, ((prefix[s + win_len] - prefix[s]) / win_len) * 100.0)
        for s in range(n - win_len + 1)
    ]
    cands.sort(key=lambda item: item[1], reverse=True)
    chosen: list[dict[str, Any]] = []
    for start, score in cands:
        if len(chosen) >= k:
            break
        if any(abs(item["start_idx"] - start) < gap for item in chosen):
            continue
        chosen.append({"start_idx": start, "end_idx": start + win_len, "score": round(score, 3)})
    return {"windows": chosen, "backend": "python"}
