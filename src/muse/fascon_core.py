"""Unified Fascon v1.0.0 Native Core Engine for Muse (`muse_fascon_core.dll`).

Fuses all 5 Fascon v1.0.0 signature capabilities directly into Muse:
1. Full 7-kernel Audio/Video Native DSP Engine (zero-bounds-check 0..4096 blocks,
   0 LSB IEEE-754 parity including soft-knee `shape_and_encode_pcm16`).
2. True-SoA `#[fast_math]` Timeline Frame Telemetry Arena (`@frames[65536]`)
   with 4-lane SIMD float reductions, 1-bit filter columns, IEEE-754 key-column
   max picks, and branch-free Masked Column RMW.
3. Compile-Time Verified 7-Stage `seq` Pipeline State Machine (`F2910-F2914`) +
   ABA-Proof Generation-Tagged Priority Scheduler (`@jobs[4096]`, True-SoA
   `pick_next`, Masked Column RMW vruntime charging) + `O(1)` Bulk-Release
   `bump_arena` Pipeline Dependency DAG Validator (`@dag_scratch[256]`).
4. Constant-Time & Post-Quantum Cryptography (`FASCON2_CRYPTO`, `#[secret]`
   auto-zeroing, Windows `SystemFunction036` CSPRNG): FIPS 202 SHA3-256 &
   SHAKE256, RFC 8439 ChaCha20-Poly1305 AEAD secret vault, and NIST FIPS 204
   ML-DSA-65 post-quantum digital signatures (`pk=1952B`, `sk=4032B`, `sig=3309B`).
"""
from __future__ import annotations

import base64
import ctypes
import json
import math
import os
import sys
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
_FRAMES_LOCK = threading.Lock()
_JOBS_LOCK = threading.Lock()

STAGE_NAMES: dict[int, str] = {
    0: "INIT",
    1: "SCRIPT_READY",
    2: "VOICE_SYNTH",
    3: "STORYBOARD",
    4: "KEYFRAMES",
    5: "VIDEO_RENDER",
    6: "AUDIO_MASTER",
    255: "EXPORT_DONE",
}

STATE_NAMES: dict[int, str] = {
    0: "QUEUED",
    1: "RUNNING",
    2: "PAUSED",
    3: "DONE",
    4: "FAILED",
    5: "CANCELLED",
}

SIGNALS: dict[str, int] = {
    "advance": 1,
    "fail": 2,
    "cancel": 3,
    "pause": 4,
    "resume": 5,
}

MLDSA65_PK_BYTES = 1952
MLDSA65_SK_BYTES = 4032
MLDSA65_SIG_BYTES = 3309
CHACHA_KEY_BYTES = 32
CHACHA_NONCE_BYTES = 12
CHACHA_TAG_BYTES = 16


def resolve_fascon_core_lib(*, explicit_path: str | Path | None = None) -> Path | None:
    """Locate the compiled unified `muse_fascon_core` shared library across bundled & dev layouts."""
    lib_name = (
        "muse_fascon_core.dll"
        if os.name == "nt"
        else ("libmuse_fascon_core.dylib" if sys.platform == "darwin" else "libmuse_fascon_core.so")
    )
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    env_override = os.environ.get("MUSE_FASCON_CORE_LIB", "").strip()
    if env_override:
        candidates.append(Path(env_override))
    # PyInstaller onefile / onedir bundled native libraries
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = Path(meipass)
        candidates.append(mp / lib_name)
        candidates.append(mp / "native" / lib_name)
    # Adjacent to frozen executable or portable sidecar runtime
    try:
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / lib_name)
        candidates.append(exe_dir / "native" / lib_name)
    except OSError:
        pass
    sidecar_rt = os.environ.get("MUSE_SIDECAR_RUNTIME", "").strip()
    if sidecar_rt:
        rt_path = Path(sidecar_rt)
        candidates.append(rt_path / "native" / lib_name)
        candidates.append(rt_path / lib_name)
    # Package-local bundled native folder
    candidates.append(Path(__file__).resolve().parent / "_native" / lib_name)
    # Developer / CI build directories
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if target_dir:
        candidates.append(Path(target_dir) / "release" / lib_name)
    temp_target = Path(tempfile.gettempdir()) / "muse-cargo-target"
    candidates.append(temp_target / "release" / lib_name)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "native" / "muse-fascon-core" / "dist" / lib_name)
    candidates.append(project_root / "native" / "muse-fascon-core" / "target" / "release" / lib_name)

    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                return cand.resolve()
        except OSError:
            continue
    return None


def _bind_core_lib(lib: ctypes.CDLL) -> ctypes.CDLL:
    lib.muse_fascon_core_abi_version.argtypes = []
    lib.muse_fascon_core_abi_version.restype = ctypes.c_uint32

    # Pillar 1: DSP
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

    # Pillar 2: True-SoA Telemetry Arena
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
    lib.muse_fascon_frames_cut_count.argtypes = []
    lib.muse_fascon_frames_cut_count.restype = ctypes.c_uint64
    lib.muse_fascon_frames_peak_motion.argtypes = []
    lib.muse_fascon_frames_peak_motion.restype = ctypes.c_double
    lib.muse_fascon_frames_boost_speech_energy.argtypes = [ctypes.c_double]
    lib.muse_fascon_frames_boost_speech_energy.restype = None
    lib.muse_fascon_frames_reset_cut_motion.argtypes = [ctypes.c_double]
    lib.muse_fascon_frames_reset_cut_motion.restype = None

    # Pillar 3: seq Pipeline State Machine + ABA-Proof Scheduler + bump_arena DAG
    lib.muse_fascon_jobs_clear.argtypes = []
    lib.muse_fascon_jobs_clear.restype = None
    lib.muse_fascon_job_submit.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint64]
    lib.muse_fascon_job_submit.restype = ctypes.c_uint32
    lib.muse_fascon_job_advance.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    lib.muse_fascon_job_advance.restype = ctypes.c_int32
    lib.muse_fascon_job_free.argtypes = [ctypes.c_uint32]
    lib.muse_fascon_job_free.restype = ctypes.c_int32
    lib.muse_fascon_job_inspect.argtypes = [
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint64),
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32),
    ]
    lib.muse_fascon_job_inspect.restype = ctypes.c_int32
    lib.muse_fascon_job_set_frames_done.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    lib.muse_fascon_job_set_frames_done.restype = ctypes.c_int32
    lib.muse_fascon_job_set_vruntime.argtypes = [ctypes.c_uint32, ctypes.c_uint64]
    lib.muse_fascon_job_set_vruntime.restype = ctypes.c_int32
    lib.muse_fascon_job_pick_next_queued.argtypes = []
    lib.muse_fascon_job_pick_next_queued.restype = ctypes.c_uint32
    lib.muse_fascon_job_pick_next_running.argtypes = []
    lib.muse_fascon_job_pick_next_running.restype = ctypes.c_uint32
    lib.muse_fascon_job_charge_running_vruntime.argtypes = [ctypes.c_uint64]
    lib.muse_fascon_job_charge_running_vruntime.restype = None
    lib.muse_fascon_jobs_len.argtypes = []
    lib.muse_fascon_jobs_len.restype = ctypes.c_uint64
    lib.muse_fascon_jobs_count_queued.argtypes = []
    lib.muse_fascon_jobs_count_queued.restype = ctypes.c_uint64
    lib.muse_fascon_jobs_count_running.argtypes = []
    lib.muse_fascon_jobs_count_running.restype = ctypes.c_uint64
    lib.muse_fascon_jobs_count_done.argtypes = []
    lib.muse_fascon_jobs_count_done.restype = ctypes.c_uint64
    lib.muse_fascon_jobs_count_failed.argtypes = []
    lib.muse_fascon_jobs_count_failed.restype = ctypes.c_uint64
    lib.muse_fascon_dag_validate.argtypes = [
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
    ]
    lib.muse_fascon_dag_validate.restype = ctypes.c_int32

    # Pillar 4: Constant-Time & Post-Quantum Crypto
    lib.muse_fascon_sha3_256.argtypes = [
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_sha3_256.restype = ctypes.c_int32

    lib.muse_fascon_shake256_32.argtypes = [
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_shake256_32.restype = ctypes.c_int32

    lib.muse_fascon_random_bytes.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    lib.muse_fascon_random_bytes.restype = ctypes.c_int32

    lib.muse_fascon_chacha20_poly1305_seal.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_chacha20_poly1305_seal.restype = ctypes.c_int32

    lib.muse_fascon_chacha20_poly1305_open.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_chacha20_poly1305_open.restype = ctypes.c_int32

    lib.muse_fascon_mldsa65_keygen.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    lib.muse_fascon_mldsa65_keygen.restype = ctypes.c_int32

    lib.muse_fascon_mldsa65_sign.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_mldsa65_sign.restype = ctypes.c_int32

    lib.muse_fascon_mldsa65_verify.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
    ]
    lib.muse_fascon_mldsa65_verify.restype = ctypes.c_int32

    # Phase 2 Deepening Exports (ABI v10003)
    if hasattr(lib, "muse_fascon_sidechain_duck_mix_f64"):
        lib.muse_fascon_sidechain_duck_mix_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_sidechain_duck_mix_f64.restype = ctypes.c_size_t

    if hasattr(lib, "muse_fascon_frame_luma_diagnostics_u8"):
        lib.muse_fascon_frame_luma_diagnostics_u8.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_frame_luma_diagnostics_u8.restype = ctypes.c_int

    if hasattr(lib, "muse_fascon_cosine_batch_f32"):
        lib.muse_fascon_cosine_batch_f32.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_float),
        ]
        lib.muse_fascon_cosine_batch_f32.restype = ctypes.c_size_t

    if hasattr(lib, "muse_fascon_cosine_topk_f32"):
        lib.muse_fascon_cosine_topk_f32.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_float),
        ]
        lib.muse_fascon_cosine_topk_f32.restype = ctypes.c_size_t

    if hasattr(lib, "muse_fascon_kg_bfs_distances"):
        lib.muse_fascon_kg_bfs_distances.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_int32),
        ]
        lib.muse_fascon_kg_bfs_distances.restype = ctypes.c_int32

    # Phase 3 Full Optimization Exports (ABI v10004)
    if hasattr(lib, "muse_fascon_audio_loudness_stats_f64"):
        lib.muse_fascon_audio_loudness_stats_f64.argtypes = [
            ctypes.POINTER(ctypes.c_double),
            ctypes.c_size_t,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_audio_loudness_stats_f64.restype = ctypes.c_int

    if hasattr(lib, "muse_fascon_laplacian_var_u8"):
        lib.muse_fascon_laplacian_var_u8.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_laplacian_var_u8.restype = ctypes.c_int

    if hasattr(lib, "muse_fascon_frame_diff_u8"):
        lib.muse_fascon_frame_diff_u8.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        lib.muse_fascon_frame_diff_u8.restype = ctypes.c_int

    if hasattr(lib, "muse_fascon_rrf_fuse_topk_f32"):
        lib.muse_fascon_rrf_fuse_topk_f32.argtypes = [
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_size_t,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_float,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_float),
        ]
        lib.muse_fascon_rrf_fuse_topk_f32.restype = ctypes.c_size_t

    if hasattr(lib, "muse_fascon_simhash_near_dups_u64"):
        lib.muse_fascon_simhash_near_dups_u64.argtypes = [
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.c_size_t,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
        ]
        lib.muse_fascon_simhash_near_dups_u64.restype = ctypes.c_size_t

    # Phase 4 Extreme Optimization Exports (ABI v10005, Pillars 14-19)
    from .fascon_kernels import bind_phase4_kernels
    from .fascon_phase5 import bind_phase5_kernels

    bind_phase4_kernels(lib)
    bind_phase5_kernels(lib)
    return lib


def load_fascon_core_lib() -> ctypes.CDLL | None:
    """Load and cache `muse_fascon_core.dll` (returns None if disabled or missing)."""
    global _LIB_CACHE, _LIB_PROBED, _LIB_PATH
    if _LIB_PROBED:
        return _LIB_CACHE
    _LIB_PROBED = True
    if os.environ.get("MUSE_DISABLE_FASCON_CORE", "").strip().lower() in ("1", "true", "yes"):
        return None
    if os.environ.get("MUSE_DISABLE_FASCON_DSP", "").strip().lower() in ("1", "true", "yes"):
        return None
    path = resolve_fascon_core_lib()
    if path is None:
        return None
    try:
        lib = _bind_core_lib(ctypes.CDLL(str(path)))
        _LIB_CACHE = lib
        _LIB_PATH = path
        return lib
    except OSError:
        return None


def _require_lib() -> ctypes.CDLL:
    lib = load_fascon_core_lib()
    if lib is None:
        raise RuntimeError("muse_fascon_core native library is not available")
    return lib


def fascon_core_info() -> dict[str, Any]:
    """Return status, ABI version, and fused Fascon v1.0.0 capabilities."""
    lib = load_fascon_core_lib()
    available = lib is not None
    abi_version = int(lib.muse_fascon_core_abi_version()) if lib is not None else 0
    return {
        "available": available,
        "engine": "fascon-1.0.0-unified-core",
        "abi_version": abi_version,
        "core_lib": str(_LIB_PATH) if _LIB_PATH is not None else None,
        "numpy": _np is not None,
        "pillars": {
            "dsp_7_kernels": available and _np is not None,
            "true_soa_telemetry_65536": available and _np is not None,
            "seq_pipeline_scheduler_4096": available,
            "bump_arena_dag_validator_256": available,
            "pqc_crypto_sha3_chacha_mldsa65": available,
            "sidechain_duck_mix_f64": available and _np is not None and abi_version >= 10003,
            "frame_luma_diagnostics_u8": available and _np is not None and abi_version >= 10003,
            "vector_cosine_topk_f32": available and _np is not None and abi_version >= 10003,
            "kg_bfs_bump_arena_256": available and abi_version >= 10003,
            "audio_loudness_stats_f64": available and _np is not None and abi_version >= 10004,
            "visual_laplacian_diff_u8": available and _np is not None and abi_version >= 10004,
            "memory_rrf_hybrid_rerank_f32": available and _np is not None and abi_version >= 10004,
            "memory_simhash_dedup_u64": available and _np is not None and abi_version >= 10004,
            "radar_simhash_query_u64": available and _np is not None and abi_version >= 10005,
            "audio_highlights_median_mad_f64": available and _np is not None and abi_version >= 10005,
            "audio_synth_pcm16_suite": available and _np is not None and abi_version >= 10005,
            "face_keyframe_stabilize_f64": available and _np is not None and abi_version >= 10005,
            "hero_frame_score_rgb_u8": available and _np is not None and abi_version >= 10005,
            "voice_resample_pan_i16": available and _np is not None and abi_version >= 10005,
            "vector_ivf_int8_topk": available and _np is not None and abi_version >= 10006,
            "rgb_visual_signature_u8": available and abi_version >= 10006,
            "rgb_canvas_backdrop_scrim_u8": available and _np is not None and abi_version >= 10006,
            "utf8_simhash_bm25_topk": available and _np is not None and abi_version >= 10006,
            "podcast_prosody_synth_i16": available and _np is not None and abi_version >= 10006,
            "jsonl_tail_index_u8": available and _np is not None and abi_version >= 10006,
            "scrim_pil_zerocopy_rgbx_u8": available and _np is not None and abi_version >= 10007,
            "rgb_signature_avx2_channel_u8": available and abi_version >= 10007,
            "vector_ivf_kmeans_partition_f32": available and _np is not None and abi_version >= 10007,
        },
        "stage_names": dict(STAGE_NAMES),
        "state_names": dict(STATE_NAMES),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 1: Complete 7-Kernel Native DSP Suite
# ─────────────────────────────────────────────────────────────────────────────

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
    lib = load_fascon_core_lib()
    if lib is None or _np is None:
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


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 2: True-SoA #[fast_math] Timeline Telemetry Arena (@frames[65536])
# ─────────────────────────────────────────────────────────────────────────────

class FasconFrameTelemetry:
    """Thread-safe interface to Fascon's 65,536-slot True-SoA frame arena."""

    FLAG_SPEECH = 1
    FLAG_CUT = 2

    @classmethod
    def load(
        cls,
        rms_energy: Sequence[float] | Any,
        motion_score: Sequence[float] | Any,
        pitch_hz: Sequence[float] | Any,
        flags: Sequence[int] | Any,
    ) -> int:
        lib = _require_lib()
        if _np is None:
            raise RuntimeError("NumPy is required for FasconFrameTelemetry")
        rms_a = _np.ascontiguousarray(_np.asarray(rms_energy, dtype=_np.float64).reshape(-1))
        mot_a = _np.ascontiguousarray(_np.asarray(motion_score, dtype=_np.float64).reshape(-1))
        pit_a = _np.ascontiguousarray(_np.asarray(pitch_hz, dtype=_np.float32).reshape(-1))
        flg_a = _np.ascontiguousarray(_np.asarray(flags, dtype=_np.uint32).reshape(-1))
        n = min(int(rms_a.size), int(mot_a.size), int(pit_a.size), int(flg_a.size), 65536)
        with _FRAMES_LOCK:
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
        lib = _require_lib()
        with _FRAMES_LOCK:
            frames = int(lib.muse_fascon_frames_len())
            speech_cnt = int(lib.muse_fascon_frames_speech_count())
            cut_cnt = int(lib.muse_fascon_frames_cut_count())
            total_e = float(lib.muse_fascon_frames_total_energy())
            speech_e = float(lib.muse_fascon_frames_speech_energy())
            peak_m = float(lib.muse_fascon_frames_peak_motion())
            if not math.isfinite(peak_m):
                peak_m = 0.0
            return {
                "frames": frames,
                "total_energy": total_e,
                "speech_energy": speech_e,
                "speech_count": speech_cnt,
                "cut_count": cut_cnt,
                "peak_motion": peak_m,
            }

    @classmethod
    def boost_speech_energy(cls, delta: float) -> None:
        lib = _require_lib()
        with _FRAMES_LOCK:
            lib.muse_fascon_frames_boost_speech_energy(float(delta))

    @classmethod
    def reset_cut_motion(cls, val: float) -> None:
        lib = _require_lib()
        with _FRAMES_LOCK:
            lib.muse_fascon_frames_reset_cut_motion(float(val))


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 3: Compile-Time Verified `seq` Pipeline State Machine +
#           ABA-Proof Generation-Tagged Priority Scheduler + `bump_arena` DAG
# ─────────────────────────────────────────────────────────────────────────────

class FasconPipelineScheduler:
    """Thread-safe interface to Fascon's `@jobs[4096]` scheduler, 7-stage `seq`
    pipeline state machine, and `O(1)` bulk-release `@dag_scratch` DAG validator."""

    @classmethod
    def clear(cls) -> None:
        lib = _require_lib()
        with _JOBS_LOCK:
            lib.muse_fascon_jobs_clear()

    @classmethod
    def submit(
        cls,
        ext_id: int,
        *,
        priority: int = 3,
        initial_vruntime: int | None = None,
    ) -> int:
        lib = _require_lib()
        prio = max(1, min(100, int(priority)))
        vr = int(initial_vruntime) if initial_vruntime is not None else prio * 1000
        with _JOBS_LOCK:
            handle = int(lib.muse_fascon_job_submit(int(ext_id) & 0xFFFFFFFF, prio, max(0, vr)))
        if handle == 0:
            raise RuntimeError("Fascon @jobs arena is full (4096 live jobs)")
        return handle

    @classmethod
    def inspect(cls, handle: int) -> dict[str, Any] | None:
        lib = _require_lib()
        ext_id = ctypes.c_uint32()
        vruntime = ctypes.c_uint64()
        priority = ctypes.c_uint32()
        state = ctypes.c_uint8()
        step = ctypes.c_uint8()
        progress_pct = ctypes.c_uint32()
        frames_done = ctypes.c_uint32()
        error_code = ctypes.c_uint32()
        with _JOBS_LOCK:
            rc = int(
                lib.muse_fascon_job_inspect(
                    int(handle) & 0xFFFFFFFF,
                    ctypes.byref(ext_id),
                    ctypes.byref(vruntime),
                    ctypes.byref(priority),
                    ctypes.byref(state),
                    ctypes.byref(step),
                    ctypes.byref(progress_pct),
                    ctypes.byref(frames_done),
                    ctypes.byref(error_code),
                )
            )
        if rc != 1:
            return None
        st_code = int(state.value)
        step_code = int(step.value)
        return {
            "handle": int(handle) & 0xFFFFFFFF,
            "generation": (int(handle) & 0xFFFFFFFF) >> 12,
            "slot_index": (int(handle) & 0xFFFFFFFF) & 0xFFF,
            "ext_id": int(ext_id.value),
            "vruntime": int(vruntime.value),
            "priority": int(priority.value),
            "state_code": st_code,
            "state": STATE_NAMES.get(st_code, f"UNKNOWN({st_code})"),
            "step_code": step_code,
            "stage": STAGE_NAMES.get(step_code, f"STEP({step_code})"),
            "progress_pct": int(progress_pct.value),
            "frames_done": int(frames_done.value),
            "error_code": int(error_code.value),
        }

    @classmethod
    def advance(cls, handle: int, signal: str | int = "advance") -> dict[str, Any]:
        lib = _require_lib()
        if isinstance(signal, str):
            sig_code = SIGNALS.get(signal.strip().lower())
            if sig_code is None:
                raise ValueError(f"Unknown pipeline signal: {signal!r}")
        else:
            sig_code = int(signal)
        with _JOBS_LOCK:
            rc = int(lib.muse_fascon_job_advance(int(handle) & 0xFFFFFFFF, sig_code))
        if rc == -2:
            return {"ok": False, "stale_id": True, "done": False, "job": None}
        return {"ok": True, "stale_id": False, "done": rc == 1, "job": cls.inspect(handle)}

    @classmethod
    def free(cls, handle: int) -> bool:
        lib = _require_lib()
        with _JOBS_LOCK:
            return int(lib.muse_fascon_job_free(int(handle) & 0xFFFFFFFF)) == 1

    @classmethod
    def set_frames_done(cls, handle: int, frames: int) -> bool:
        lib = _require_lib()
        with _JOBS_LOCK:
            return int(lib.muse_fascon_job_set_frames_done(int(handle) & 0xFFFFFFFF, max(0, int(frames)))) == 1

    @classmethod
    def set_vruntime(cls, handle: int, vruntime: int) -> bool:
        lib = _require_lib()
        with _JOBS_LOCK:
            return int(lib.muse_fascon_job_set_vruntime(int(handle) & 0xFFFFFFFF, max(0, int(vruntime)))) == 1

    @classmethod
    def pick_next_queued(cls) -> int | None:
        lib = _require_lib()
        with _JOBS_LOCK:
            h = int(lib.muse_fascon_job_pick_next_queued())
        return h if h != 0 else None

    @classmethod
    def pick_next_running(cls) -> int | None:
        lib = _require_lib()
        with _JOBS_LOCK:
            h = int(lib.muse_fascon_job_pick_next_running())
        return h if h != 0 else None

    @classmethod
    def charge_running_vruntime(cls, delta: int) -> None:
        lib = _require_lib()
        with _JOBS_LOCK:
            lib.muse_fascon_job_charge_running_vruntime(max(0, int(delta)))

    @classmethod
    def summary(cls) -> dict[str, int]:
        lib = _require_lib()
        with _JOBS_LOCK:
            return {
                "live_jobs": int(lib.muse_fascon_jobs_len()),
                "capacity": 4096,
                "queued": int(lib.muse_fascon_jobs_count_queued()),
                "running": int(lib.muse_fascon_jobs_count_running()),
                "done": int(lib.muse_fascon_jobs_count_done()),
                "failed": int(lib.muse_fascon_jobs_count_failed()),
            }

    @classmethod
    def validate_dag(cls, node_count: int, edges: Sequence[tuple[int, int]]) -> dict[str, Any]:
        """Validate a pipeline dependency graph inside Fascon's O(1) `bump_arena @dag_scratch`."""
        lib = _require_lib()
        nc = int(node_count)
        ec = len(edges)
        if nc <= 0 or nc > 256 or ec > 512:
            return {"valid": False, "reason": "bounds_exceeded", "max_depth": 0, "node_count": nc, "edge_count": ec}
        from_arr = (ctypes.c_uint32 * max(1, ec))()
        to_arr = (ctypes.c_uint32 * max(1, ec))()
        for idx, (u, v) in enumerate(edges):
            if u < 0 or v < 0:
                return {"valid": False, "reason": "invalid_node_index", "max_depth": 0, "node_count": nc, "edge_count": ec}
            from_arr[idx] = int(u)
            to_arr[idx] = int(v)
        with _JOBS_LOCK:
            rc = int(lib.muse_fascon_dag_validate(nc, from_arr, to_arr, ec))
        if rc == -1:
            return {"valid": False, "reason": "cycle_detected", "max_depth": 0, "node_count": nc, "edge_count": ec}
        if rc < 0:
            return {"valid": False, "reason": "invalid_node_index", "max_depth": 0, "node_count": nc, "edge_count": ec}
        return {"valid": True, "reason": "ok", "max_depth": rc, "node_count": nc, "edge_count": ec}


# ─────────────────────────────────────────────────────────────────────────────
# Pillar 4: Constant-Time & Post-Quantum Cryptography (`FASCON2_CRYPTO`)
# ─────────────────────────────────────────────────────────────────────────────

class FasconPqcCrypto:
    """Zero-heap constant-time SHA3-256, ChaCha20-Poly1305 AEAD, and FIPS 204 ML-DSA-65."""

    @classmethod
    def sha3_256(cls, data: bytes) -> bytes:
        lib = _require_lib()
        out = ctypes.create_string_buffer(32)
        rc = int(lib.muse_fascon_sha3_256(data, len(data), out))
        if rc != 0:
            raise RuntimeError("Fascon SHA3-256 failed")
        return out.raw

    @classmethod
    def sha3_256_hex(cls, data: bytes) -> str:
        return cls.sha3_256(data).hex()

    @classmethod
    def shake256_32(cls, data: bytes) -> bytes:
        lib = _require_lib()
        out = ctypes.create_string_buffer(32)
        rc = int(lib.muse_fascon_shake256_32(data, len(data), out))
        if rc != 0:
            raise RuntimeError("Fascon SHAKE256 failed")
        return out.raw

    @classmethod
    def random_bytes(cls, length: int) -> bytes:
        lib = _require_lib()
        n = int(length)
        if n < 0:
            raise ValueError("length must be non-negative")
        if n == 0:
            return b""
        out = ctypes.create_string_buffer(n)
        rc = int(lib.muse_fascon_random_bytes(out, n))
        if rc != 0:
            raise RuntimeError("Fascon CSPRNG failed")
        return out.raw

    @classmethod
    def derive_key(cls, secret_material: bytes) -> bytes:
        """Derive a 32-byte ChaCha20-Poly1305 key via FIPS 202 SHAKE256."""
        return cls.shake256_32(secret_material)

    @classmethod
    def chacha20_poly1305_seal(
        cls,
        key32: bytes,
        plaintext: bytes,
        *,
        aad: bytes = b"",
        nonce12: bytes | None = None,
    ) -> tuple[bytes, bytes, bytes]:
        lib = _require_lib()
        if len(key32) != CHACHA_KEY_BYTES:
            raise ValueError("key32 must be exactly 32 bytes")
        nonce = cls.random_bytes(CHACHA_NONCE_BYTES) if nonce12 is None else nonce12
        if len(nonce) != CHACHA_NONCE_BYTES:
            raise ValueError("nonce12 must be exactly 12 bytes")
        ct = ctypes.create_string_buffer(max(1, len(plaintext)))
        tag = ctypes.create_string_buffer(CHACHA_TAG_BYTES)
        rc = int(
            lib.muse_fascon_chacha20_poly1305_seal(
                key32, nonce, aad, len(aad), plaintext, len(plaintext), ct, tag
            )
        )
        if rc != 0:
            raise RuntimeError("Fascon ChaCha20-Poly1305 seal failed")
        return nonce, ct.raw[: len(plaintext)], tag.raw

    @classmethod
    def chacha20_poly1305_open(
        cls,
        key32: bytes,
        nonce12: bytes,
        ciphertext: bytes,
        tag16: bytes,
        *,
        aad: bytes = b"",
    ) -> bytes:
        lib = _require_lib()
        if len(key32) != CHACHA_KEY_BYTES:
            raise ValueError("key32 must be exactly 32 bytes")
        if len(nonce12) != CHACHA_NONCE_BYTES:
            raise ValueError("nonce12 must be exactly 12 bytes")
        if len(tag16) != CHACHA_TAG_BYTES:
            raise ValueError("tag16 must be exactly 16 bytes")
        pt = ctypes.create_string_buffer(max(1, len(ciphertext)))
        rc = int(
            lib.muse_fascon_chacha20_poly1305_open(
                key32, nonce12, aad, len(aad), ciphertext, len(ciphertext), tag16, pt
            )
        )
        if rc != 0:
            raise ValueError("ChaCha20-Poly1305 authentication tag mismatch")
        return pt.raw[: len(ciphertext)]

    @classmethod
    def mldsa65_keygen(cls) -> tuple[bytes, bytes]:
        lib = _require_lib()
        pk = ctypes.create_string_buffer(MLDSA65_PK_BYTES)
        sk = ctypes.create_string_buffer(MLDSA65_SK_BYTES)
        rc = int(lib.muse_fascon_mldsa65_keygen(pk, sk))
        if rc != 0:
            raise RuntimeError("Fascon ML-DSA-65 keygen failed")
        return pk.raw, sk.raw

    @classmethod
    def mldsa65_sign(
        cls,
        sk4032: bytes,
        message: bytes,
        *,
        context: bytes = b"muse-provenance-v1",
    ) -> bytes:
        lib = _require_lib()
        if len(sk4032) != MLDSA65_SK_BYTES:
            raise ValueError(f"sk4032 must be exactly {MLDSA65_SK_BYTES} bytes")
        if len(context) > 255:
            raise ValueError("ML-DSA-65 context must be <= 255 bytes")
        sig = ctypes.create_string_buffer(MLDSA65_SIG_BYTES)
        rc = int(lib.muse_fascon_mldsa65_sign(sk4032, message, len(message), context, len(context), sig))
        if rc != 0:
            raise RuntimeError("Fascon ML-DSA-65 sign failed")
        return sig.raw

    @classmethod
    def mldsa65_verify(
        cls,
        pk1952: bytes,
        message: bytes,
        signature3309: bytes,
        *,
        context: bytes = b"muse-provenance-v1",
    ) -> bool:
        lib = _require_lib()
        if len(pk1952) != MLDSA65_PK_BYTES or len(signature3309) != MLDSA65_SIG_BYTES or len(context) > 255:
            return False
        rc = int(
            lib.muse_fascon_mldsa65_verify(
                pk1952, message, len(message), context, len(context), signature3309
            )
        )
        return rc == 1

    @classmethod
    def sign_artifact_provenance(
        cls,
        sk4032: bytes,
        payload: bytes,
        *,
        metadata: dict[str, Any] | None = None,
        context: bytes = b"muse-provenance-v1",
    ) -> dict[str, Any]:
        """Compute SHA3-256 digest and sign a canonical Muse provenance envelope with ML-DSA-65."""
        digest_hex = cls.sha3_256_hex(payload)
        envelope = {
            "algorithm": "ML-DSA-65+SHA3-256",
            "context": context.decode("utf-8", errors="replace"),
            "payload_bytes": len(payload),
            "sha3_256": digest_hex,
            "metadata": metadata or {},
        }
        canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        sig = cls.mldsa65_sign(sk4032, canonical, context=context)
        return {
            **envelope,
            "signature_b64": base64.b64encode(sig).decode("ascii"),
        }

    @classmethod
    def verify_artifact_provenance(cls, pk1952: bytes, payload: bytes, manifest: dict[str, Any]) -> bool:
        """Verify both SHA3-256 content integrity and ML-DSA-65 post-quantum signature."""
        expected_digest = manifest.get("sha3_256")
        if not isinstance(expected_digest, str) or cls.sha3_256_hex(payload) != expected_digest:
            return False
        sig_b64 = manifest.get("signature_b64")
        if not isinstance(sig_b64, str):
            return False
        try:
            sig = base64.b64decode(sig_b64.encode("ascii"), validate=True)
        except Exception:
            return False
        ctx_str = str(manifest.get("context", "muse-provenance-v1"))
        context = ctx_str.encode("utf-8")
        envelope = {
            "algorithm": manifest.get("algorithm", "ML-DSA-65+SHA3-256"),
            "context": ctx_str,
            "payload_bytes": int(manifest.get("payload_bytes", len(payload))),
            "sha3_256": expected_digest,
            "metadata": manifest.get("metadata") or {},
        }
        canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        return cls.mldsa65_verify(pk1952, canonical, sig, context=context)


# ─────────────────────────────────────────────────────────────────────────────
# Re-export Phase 2, Phase 3 & Phase 4 Kernels from `fascon_kernels.py` (keeps module < 1200 lines)
# ─────────────────────────────────────────────────────────────────────────────
from .fascon_kernels import (  # noqa: E402, F401
    audio_loudness_stats_fascon,
    frame_diff_diagnostics_fascon,
    frame_luma_diagnostics_fascon,
    hero_frame_metrics_rgb_fascon,
    kg_bfs_distances_fascon,
    laplacian_sharpness_var_fascon,
    resample_pan_pcm16_fascon,
    rrf_hybrid_rerank_fascon,
    score_audio_windows_fascon,
    search_vectors_cosine_topk_fascon,
    sidechain_duck_mix_fascon,
    simhash64_text,
    simhash_find_near_dups_fascon,
    simhash_query_dual_fascon,
    stabilize_face_keyframes_fascon,
    synth_ambient_bed_pcm16_fascon,
    synth_harmonic_ambient_pcm16_fascon,
    synth_movement_pcm16_fascon,
    synth_soundscape_pcm16_fascon,
)
from .fascon_phase5 import (  # noqa: E402, F401
    FasconQuantizedVectorIndex,
    FasconUtf8Bm25Index,
    benchmark_bm25_csr_build_fascon,
    bm25_csr_topk_fascon,
    bm25_utf8_topk_fascon,
    build_bm25_csr_fascon,
    ivf_int8_topk_fascon,
    ivf_train_and_partition_fascon,
    jsonl_tail_scan_fascon,
    pack_utf8_corpus,
    quantize_vectors_i8_fascon,
    read_jsonl_tail_fast,
    render_radial_backdrop_rgb_fascon,
    rgb_visual_signature_fascon,
    scrim_blend_rgb_fascon,
    simhash64_batch_fast,
    simhash64_utf8_batch_fascon,
    synth_podcast_episode_pcm16_fascon,
)
