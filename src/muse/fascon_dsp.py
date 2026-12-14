"""Fascon v1.0.0 native DSP & True-SoA frame-telemetry accelerator for Muse.

Loads the compiled `muse_fascon_dsp.dll` (built from `native/muse-fascon-dsp/muse_dsp.fsc`
via `fascon.exe build` + MinGW-w64 GCC `-O3 -march=native -shared`) using `ctypes`
zero-copy NumPy buffers. Falls back gracefully to `None` when the DLL or NumPy is
absent so Muse never breaks on environments without a compiled Fascon DLL.
"""
from __future__ import annotations

import ctypes
import math
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Sequence

try:
    import numpy as _np  # type: ignore
except Exception:  # pragma: no cover - optional runtime
    _np = None  # type: ignore

_LIB_CACHE: ctypes.CDLL | None = None
_LIB_PROBED: bool = False
_LIB_PATH: Path | None = None
_ARENA_LOCK = threading.Lock()


def resolve_fascon_dsp_lib(*, explicit_path: str | Path | None = None) -> Path | None:
    """Locate a compiled unified `muse_fascon_core` or `muse_fascon_dsp` shared library."""
    core_name = (
        "muse_fascon_core.dll"
        if os.name == "nt"
        else ("libmuse_fascon_core.dylib" if os.uname().sysname == "Darwin" else "libmuse_fascon_core.so")
    )
    dsp_name = (
        "muse_fascon_dsp.dll"
        if os.name == "nt"
        else ("libmuse_fascon_dsp.dylib" if os.uname().sysname == "Darwin" else "libmuse_fascon_dsp.so")
    )
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    for env_key in ("MUSE_FASCON_CORE_LIB", "MUSE_FASCON_DSP_LIB"):
        env_override = os.environ.get(env_key, "").strip()
        if env_override:
            candidates.append(Path(env_override))
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    temp_target = Path(tempfile.gettempdir()) / "muse-cargo-target"
    project_root = Path(__file__).resolve().parents[2]
    for lib_name, subdir in ((core_name, "muse-fascon-core"), (dsp_name, "muse-fascon-dsp")):
        if target_dir:
            candidates.append(Path(target_dir) / "release" / lib_name)
        candidates.append(temp_target / "release" / lib_name)
        candidates.append(project_root / "native" / subdir / "target" / "release" / lib_name)

    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                return cand.resolve()
        except OSError:
            continue
    return None


def _load_fascon_lib() -> ctypes.CDLL | None:
    global _LIB_CACHE, _LIB_PROBED, _LIB_PATH
    if _LIB_PROBED:
        return _LIB_CACHE
    _LIB_PROBED = True
    if os.environ.get("MUSE_DISABLE_FASCON_DSP", "").strip().lower() in ("1", "true", "yes"):
        return None
    path = resolve_fascon_dsp_lib()
    if path is None:
        return None
    try:
        lib = ctypes.CDLL(str(path))

        lib.muse_fascon_biquad_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_biquad_f64.restype = ctypes.c_size_t

        lib.muse_fascon_ebu_r128_integrated_lufs_f64.argtypes = [
            ctypes.POINTER(ctypes.POINTER(ctypes.c_double)),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_ebu_r128_integrated_lufs_f64.restype = ctypes.c_int

        lib.muse_fascon_encode_stereo_panned_pcm16.argtypes = [
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
        ]
        lib.muse_fascon_encode_stereo_panned_pcm16.restype = ctypes.c_size_t

        lib.muse_fascon_compute_energy_mask_i16.argtypes = [
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
        ]
        lib.muse_fascon_compute_energy_mask_i16.restype = ctypes.c_size_t

        lib.muse_fascon_trim_and_normalize_pcm16_f32.argtypes = [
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
        lib.muse_fascon_trim_and_normalize_pcm16_f32.restype = ctypes.c_size_t

        lib.muse_fascon_trim_and_normalize_pcm16_f64.argtypes = [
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
        lib.muse_fascon_trim_and_normalize_pcm16_f64.restype = ctypes.c_size_t

        lib.muse_fascon_detect_adaptive_scene_cuts_f64.argtypes = [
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
        lib.muse_fascon_detect_adaptive_scene_cuts_f64.restype = ctypes.c_size_t

        lib.muse_fascon_frames_load.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_size_t,
        ]
        lib.muse_fascon_frames_load.restype = ctypes.c_uint64

        lib.muse_fascon_frames_len.argtypes = []
        lib.muse_fascon_frames_len.restype = ctypes.c_uint64

        lib.muse_fascon_frames_total_energy.argtypes = []
        lib.muse_fascon_frames_total_energy.restype = ctypes.c_double

        lib.muse_fascon_frames_speech_energy.argtypes = []
        lib.muse_fascon_frames_speech_energy.restype = ctypes.c_double

        lib.muse_fascon_frames_speech_count.argtypes = []
        lib.muse_fascon_frames_speech_count.restype = ctypes.c_uint64

        lib.muse_fascon_frames_peak_motion.argtypes = []
        lib.muse_fascon_frames_peak_motion.restype = ctypes.c_double

        lib.muse_fascon_frames_boost_speech_energy.argtypes = [ctypes.c_double]
        lib.muse_fascon_frames_boost_speech_energy.restype = None

        lib.muse_fascon_frames_reset_cut_motion.argtypes = [ctypes.c_double]
        lib.muse_fascon_frames_reset_cut_motion.restype = None

        if hasattr(lib, "muse_fascon_shape_and_encode_pcm16_f32"):
            lib.muse_fascon_shape_and_encode_pcm16_f32.argtypes = [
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
            lib.muse_fascon_shape_and_encode_pcm16_f32.restype = ctypes.c_size_t
            lib.muse_fascon_shape_and_encode_pcm16_f64.argtypes = [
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
            lib.muse_fascon_shape_and_encode_pcm16_f64.restype = ctypes.c_size_t

        _LIB_CACHE = lib
        _LIB_PATH = path
        return lib
    except OSError:
        return None


def fascon_dsp_backend_info() -> dict[str, Any]:
    """Return active Fascon v1.0.0 DLL status metadata."""
    lib = _load_fascon_lib()
    return {
        "available": bool(lib is not None and _np is not None),
        "fascon_lib": str(_LIB_PATH) if _LIB_PATH is not None else None,
        "numpy": _np is not None,
    }


def biquad_filter_fascon(
    samples: Sequence[float] | Any,
    b: Sequence[float],
    a: Sequence[float],
) -> list[float] | None:
    """Fascon-compiled f64 biquad IIR filter."""
    if _np is None:
        return None
    lib = _load_fascon_lib()
    if lib is None:
        return None
    arr = _np.ascontiguousarray(samples, dtype=_np.float64).reshape(-1)
    n = int(arr.size)
    if n == 0:
        return []
    out = _np.empty(n, dtype=_np.float64)
    written = int(
        lib.muse_fascon_biquad_f64(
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


def ebu_r128_integrated_lufs_fascon(
    channels: Sequence[Sequence[float] | Any],
    fs: int,
    *,
    weights: Sequence[float] | None = None,
) -> float | None:
    """Fascon-compiled ITU-R BS.1770-4 / EBU R128 integrated loudness."""
    if _np is None:
        return None
    lib = _load_fascon_lib()
    if lib is None:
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
        lib.muse_fascon_ebu_r128_integrated_lufs_f64(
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


def encode_stereo_panned_pcm16_fascon(mono_pcm16: bytes, pan: float = 0.0) -> bytes | None:
    """Fascon-compiled equal-power stereo panning from mono PCM16 bytes."""
    if _np is None:
        return None
    lib = _load_fascon_lib()
    if lib is None:
        return None
    n_samples = len(mono_pcm16) // 2
    if n_samples <= 0:
        return b""
    mono_arr = _np.frombuffer(mono_pcm16, dtype="<i2", count=n_samples)
    if not mono_arr.flags["C_CONTIGUOUS"]:
        mono_arr = _np.ascontiguousarray(mono_arr, dtype="<i2")
    out_buf = _np.empty(n_samples * 2, dtype="<i2")
    written = int(
        lib.muse_fascon_encode_stereo_panned_pcm16(
            mono_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            n_samples,
            float(pan),
            out_buf.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            n_samples * 2,
        )
    )
    return out_buf[: written * 2].tobytes() if written > 0 else b""


def compute_energy_mask_i16_fascon(
    raw_pcm_bytes: bytes | bytearray | memoryview,
    samples_per_win: int,
    thresh_sq: float,
) -> list[bool] | None:
    """Fascon-compiled i16 RMS window energy mask."""
    if _np is None or samples_per_win <= 0:
        return None
    lib = _load_fascon_lib()
    if lib is None:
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
        lib.muse_fascon_compute_energy_mask_i16(
            arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)),
            total_samples,
            int(samples_per_win),
            float(thresh_sq),
            out.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            needed,
        )
    )
    return [bool(v) for v in out[:written].tolist()] if written == needed else None


def trim_and_normalize_pcm16_fascon(
    samples: Sequence[float] | Any,
    sample_rate: int,
    *,
    silence_threshold: float = 0.0025,
    lead_pad_ms: int = 35,
    tail_pad_ms: int = 55,
    target_peak: float = 0.85,
) -> bytes | None:
    """Fascon-compiled silence trim + peak normalization + PCM16 encode."""
    if _np is None or sample_rate <= 0:
        return None
    lib = _load_fascon_lib()
    if lib is None:
        return None
    if isinstance(samples, _np.ndarray) and samples.dtype == _np.float32:
        arr = _np.ascontiguousarray(samples, dtype=_np.float32).reshape(-1)
        is_f32 = True
    else:
        arr = _np.ascontiguousarray(samples, dtype=_np.float64).reshape(-1)
        is_f32 = False
    n = int(arr.size)
    if n == 0:
        return b""
    out_buf = _np.empty(n, dtype="<i2")
    if is_f32:
        written = int(
            lib.muse_fascon_trim_and_normalize_pcm16_f32(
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
        )
    else:
        written = int(
            lib.muse_fascon_trim_and_normalize_pcm16_f64(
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
        )
    return out_buf[:written].tobytes() if written > 0 else b""


def detect_adaptive_scene_cuts_fascon(
    frame_scores: Sequence[float],
    *,
    fps: float = 24.0,
    adaptive_ratio: float = 3.0,
    min_content_val: float = 12.0,
    window_width: int = 3,
    min_scene_seconds: float = 0.6,
) -> list[dict[str, float | int]] | None:
    """Fascon-compiled adaptive rolling-average scene cut detector."""
    if _np is None:
        return None
    lib = _load_fascon_lib()
    if lib is None:
        return None
    arr = _np.ascontiguousarray(frame_scores, dtype=_np.float64).reshape(-1)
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
        lib.muse_fascon_detect_adaptive_scene_cuts_f64(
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


class FasconFrameTelemetry:
    """Thread-safe Python wrapper over Fascon's 65,536-slot True-SoA #[fast_math] arena.

    Showcases Fascon 1.0's signature float True-SoA columns (`f20_col_sum_f64`,
    `f20_col_sum_f64_m`, `f20_col_pick_key`, and `f20_col_masked_add_f64`) on
    Muse video/audio timeline frame telemetry.
    """

    FLAG_SPEECH = 1
    FLAG_CUT = 2
    MAX_FRAMES = 65536

    @classmethod
    def is_available(cls) -> bool:
        return _load_fascon_lib() is not None and _np is not None

    @classmethod
    def load_frames(
        cls,
        rms_energy: Sequence[float] | Any,
        motion_score: Sequence[float] | Any,
        pitch_hz: Sequence[float] | Any,
        flags: Sequence[int] | Any,
    ) -> int:
        if _np is None:
            raise RuntimeError("NumPy is required for FasconFrameTelemetry")
        lib = _load_fascon_lib()
        if lib is None:
            raise RuntimeError("muse_fascon_dsp DLL is not available")
        rms_a = _np.ascontiguousarray(rms_energy, dtype=_np.float64).reshape(-1)
        mot_a = _np.ascontiguousarray(motion_score, dtype=_np.float64).reshape(-1)
        pit_a = _np.ascontiguousarray(pitch_hz, dtype=_np.float32).reshape(-1)
        flg_a = _np.ascontiguousarray(flags, dtype=_np.uint32).reshape(-1)
        n = min(int(rms_a.size), int(mot_a.size), int(pit_a.size), int(flg_a.size), cls.MAX_FRAMES)
        with _ARENA_LOCK:
            return int(
                lib.muse_fascon_frames_load(
                    rms_a.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                    mot_a.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
                    pit_a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                    flg_a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
                    n,
                )
            )

    @classmethod
    def summary(cls) -> dict[str, float | int]:
        lib = _load_fascon_lib()
        if lib is None:
            raise RuntimeError("muse_fascon_dsp DLL is not available")
        with _ARENA_LOCK:
            return {
                "frames": int(lib.muse_fascon_frames_len()),
                "total_energy": float(lib.muse_fascon_frames_total_energy()),
                "speech_energy": float(lib.muse_fascon_frames_speech_energy()),
                "speech_count": int(lib.muse_fascon_frames_speech_count()),
                "peak_motion": float(lib.muse_fascon_frames_peak_motion()),
            }

    @classmethod
    def boost_speech_energy(cls, delta: float) -> None:
        lib = _load_fascon_lib()
        if lib is None:
            raise RuntimeError("muse_fascon_dsp DLL is not available")
        with _ARENA_LOCK:
            lib.muse_fascon_frames_boost_speech_energy(float(delta))

    @classmethod
    def reset_cut_motion(cls, val: float) -> None:
        lib = _load_fascon_lib()
        if lib is None:
            raise RuntimeError("muse_fascon_dsp DLL is not available")
        with _ARENA_LOCK:
            lib.muse_fascon_frames_reset_cut_motion(float(val))


def shape_and_encode_pcm16_fascon(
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
    """Fascon v1.0.0 RMS-anchored expressive dynamic shaping -> 16-bit LE PCM."""
    lib = _load_fascon_lib()
    if lib is None or _np is None or not hasattr(lib, "muse_fascon_shape_and_encode_pcm16_f32"):
        return None
    if sample_rate <= 0:
        return b""
    if isinstance(samples, _np.ndarray):
        arr = _np.ascontiguousarray(samples.reshape(-1))
        if arr.dtype not in (_np.float32, _np.float64):
            arr = _np.ascontiguousarray(arr, dtype=_np.float64)
    else:
        arr = _np.ascontiguousarray(_np.asarray(samples, dtype=_np.float64).reshape(-1))
    n = int(arr.size)
    if n == 0:
        return b""
    out_buf = _np.empty(n, dtype="<i2")
    if arr.dtype == _np.float32:
        m = lib.muse_fascon_shape_and_encode_pcm16_f32(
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
        m = lib.muse_fascon_shape_and_encode_pcm16_f64(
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
