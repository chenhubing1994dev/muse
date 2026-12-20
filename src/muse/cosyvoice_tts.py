"""Offline local CosyVoice3 expressive neural TTS adapter for Muse narration.

Discovers a locally provisioned Fun-CosyVoice3 model (under ``tts-engines/CosyVoice``
or via ``MUSE_COSYVOICE_*`` environment variables) without ever downloading models
during synthesis. Runs a single warm worker subprocess per batch so the 0.5B model
loads once across all beats/scenes, applies Expressive Voice Director v2 multi-beat
prosody (native ``[breath]`` / ``[quick_breath]`` / ``<strong>`` tokens with
``text_frontend=False``, dynamic ``speed``, RMS-anchored crescendo shaping with smooth
``tanh`` soft-clipping, and anti-click cosine fades), emits standard 16-bit PCM WAV
(``pcm_s16le``), and supports L1 content-hash beat caching.
"""
from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from muse.process_utils import no_console_window_kwargs
from muse.voice_emotion_director import (
    direct_narration_script,
    has_cosyvoice_control_tokens,
    resolve_default_persona_for_profile,
    resolve_energy_profile,
)

COSYVOICE_ENGINE_ID = "cosyvoice3_instruct2_local"
COSYVOICE_LICENSE = "Apache-2.0"

VOICE_PERSONAS: dict[str, tuple[str, ...]] = {
    "energetic_host": (
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "female_host": (
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "male_host": (
        "asset/cross_lingual_prompt.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "warm_male": (
        "asset/cross_lingual_prompt.wav",
        "voice-samples/03_low_sultry.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "midnight_soul": (
        "voice-samples/03_low_sultry.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "female_soul": (
        "voice-samples/03_low_sultry.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "bright_vivid": (
        "voice-samples/02_playful_sweet.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "female_bright": (
        "voice-samples/02_playful_sweet.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "languid_cinematic": (
        "voice-samples/01_sexy_languid.wav",
        "voice-samples/03_low_sultry.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "zh_yujie": (
        "voice-samples/01_sexy_languid.wav",
        "voice-samples/03_low_sultry.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "zh_yujie_midnight": (
        "voice-samples/03_low_sultry.wav",
        "voice-samples/01_sexy_languid.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "zh_yujie_electric": (
        "voice-samples/04_confident_allure.wav",
        "voice-samples/02_playful_sweet.wav",
        "voice-samples/01_sexy_languid.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "zh_yujie_sweet": (
        "voice-samples/02_playful_sweet.wav",
        "voice-samples/01_sexy_languid.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "zh_rogue_male": (
        "asset/cross_lingual_prompt.wav",
        "voice-samples/03_low_sultry.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "guhuozai_zh": (
        "asset/cross_lingual_prompt.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "hk_yujie": (
        "voice-samples/01_sexy_languid.wav",
        "voice-samples/03_low_sultry.wav",
        "voice-samples/04_confident_allure.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "cantonese_yujie": (
        "voice-samples/01_sexy_languid.wav",
        "voice-samples/03_low_sultry.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "hk_yujie_midnight": (
        "voice-samples/03_low_sultry.wav",
        "voice-samples/01_sexy_languid.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "hk_yujie_electric": (
        "voice-samples/02_playful_sweet.wav",
        "voice-samples/04_confident_allure.wav",
        "voice-samples/01_sexy_languid.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "hk_rogue_male": (
        "asset/cross_lingual_prompt.wav",
        "voice-samples/03_low_sultry.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "guhuozai_hk": (
        "asset/cross_lingual_prompt.wav",
        "asset/zero_shot_prompt.wav",
    ),
    "classic_clean": (
        "asset/zero_shot_prompt.wav",
        "voice-samples/04_confident_allure.wav",
    ),
}


def resolve_persona_prompt_wav(
    cosyvoice_root: Path | None,
    voice_persona: str | None,
    fallback_prompt_wav: Path,
) -> Path:
    """Resolve the best local reference WAV for a specific beat/speaker persona."""
    key = str(voice_persona or "").strip().lower()
    if cosyvoice_root is not None and key in VOICE_PERSONAS:
        for rel in VOICE_PERSONAS[key]:
            cand = (cosyvoice_root / rel).resolve()
            if cand.is_file():
                return cand
    return fallback_prompt_wav


def encode_stereo_panned_pcm16(mono_pcm16: bytes, *, pan: float = 0.0) -> bytes:
    """Up-mix mono 16-bit LE PCM to stereo using constant-power panning (``pan`` in ``[-1, +1]``)."""
    n_samples = len(mono_pcm16) // 2
    if n_samples == 0:
        return b""
    try:
        from muse.native_dsp import encode_stereo_panned_pcm16_fast

        fast = encode_stereo_panned_pcm16_fast(mono_pcm16, pan=pan)
        if fast is not None:
            return fast
    except Exception:
        pass
    clamped_pan = max(-0.85, min(0.85, float(pan)))
    theta = (clamped_pan + 1.0) * (math.pi / 4.0)
    # Normalize center (pan=0 -> 1/sqrt(2)) up by sqrt(2) so loudness matches mono cleanly
    gain_l = math.cos(theta) * math.sqrt(2.0)
    gain_r = math.sin(theta) * math.sqrt(2.0)
    mono_vals = struct.unpack(f"<{n_samples}h", mono_pcm16)
    stereo = bytearray(n_samples * 4)
    for idx, sample in enumerate(mono_vals):
        lv = max(-32767, min(32767, int(round(sample * gain_l))))
        rv = max(-32767, min(32767, int(round(sample * gain_r))))
        struct.pack_into("<hh", stereo, idx * 4, lv, rv)
    return bytes(stereo)

_MANDARIN_ROLE_INSTRUCTS: dict[str, str] = {
    "hook": "You are a helpful assistant. 请用能量充沛、眼神发亮、带强烈好奇心与真实呼吸感的真人讲述者语气开场，抑扬顿挫鲜明，绝不机械朗读。<|endofprompt|>",
    "context": "You are a helpful assistant. 请用松弛自然、有温度有共鸣、像挚友面对面分享一样的普通话生动讲述，轻重缓急分明。<|endofprompt|>",
    "insight": "You are a helpful assistant. 请用胸腔饱满、沉稳有力、层层递进的真人旁白口吻讲述，关键重音掷地有声、富有渲染力。<|endofprompt|>",
    "proof": "You are a helpful assistant. 请用清晰笃定、节奏明快、充满说服力与能量的真人讲述语气展开，情绪饱满。<|endofprompt|>",
    "cta": "You are a helpful assistant. 请用真挚温暖、昂扬带笑意的口吻收尾，把鼓励与力量传递给观众，余韵十足。<|endofprompt|>",
    "default": "You are a helpful assistant. 请用真挚炙热、富有呼吸感、情绪层次与抑扬顿挫的真人旁白口吻讲述，传递鲜活能量，避免机械腔。<|endofprompt|>",
}

_CANTONESE_ROLE_INSTRUCTS: dict[str, str] = {
    "hook": "You are a helpful assistant. 请用自然地道、情绪鲜活、带强烈好奇心同现场感染力的港式粤语娓娓道来。<|endofprompt|>",
    "context": "You are a helpful assistant. 请用轻松自然、有烟火气同共鸣感的地道香港粤语生动讲述，句间有呼吸起伏。<|endofprompt|>",
    "insight": "You are a helpful assistant. 请用声线饱满、抑扬顿挫鲜明、极具渲染力的地道香港粤语层层推进。<|endofprompt|>",
    "proof": "You are a helpful assistant. 请用清晰爽快、笃定有力的地道香港粤语口吻分享，传递饱满能量。<|endofprompt|>",
    "cta": "You are a helpful assistant. 请用亲切温暖、带真挚笑意同鼓励感的地道香港粤语昂扬收尾。<|endofprompt|>",
    "default": "You are a helpful assistant. 请用自然地道、富有生活气息、情绪张力同抑扬顿挫的香港粤语娓娓道来。<|endofprompt|>",
}


class CosyVoiceTTSError(RuntimeError):
    """Raised when local CosyVoice3 synthesis cannot safely complete."""


def resolve_cosyvoice_instruct(
    *,
    language: str = "zh-CN",
    role: str | None = None,
    custom_instruct: str | None = None,
) -> str:
    """Return a formatted CosyVoice3 instruct prompt guaranteed to end with ``<|endofprompt|>``."""
    if custom_instruct is not None and str(custom_instruct).strip():
        raw = str(custom_instruct).strip()
        if not raw.endswith("<|endofprompt|>"):
            raw = f"{raw}<|endofprompt|>"
        return raw
    lang_norm = str(language or "zh-CN").strip().lower()
    table = (
        _CANTONESE_ROLE_INSTRUCTS
        if lang_norm.startswith(("zh-hk", "zh_hk", "yue", "cantonese"))
        else _MANDARIN_ROLE_INSTRUCTS
    )
    role_key = str(role or "default").strip().lower()
    return table.get(role_key, table["default"])


def resolve_cosyvoice_paths(
    workspace: str | Path,
    *,
    cosyvoice_root: str | Path | None = None,
    model_dir: str | Path | None = None,
    packages_dir: str | Path | None = None,
    prompt_wav: str | Path | None = None,
    voice_persona: str | None = None,
    python_executable: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve local CosyVoice3 code, model, venv packages, and persona reference WAV without downloads."""
    ws = Path(workspace).resolve()
    repo_root = Path(__file__).resolve().parents[2]

    def _first_existing_dir(candidates: Sequence[Path | None]) -> Path | None:
        for cand in candidates:
            if cand is None:
                continue
            try:
                resolved = cand.expanduser().resolve()
            except OSError:
                continue
            if resolved.is_dir():
                return resolved
        return None

    def _first_existing_file(candidates: Sequence[Path | None]) -> Path | None:
        for cand in candidates:
            if cand is None:
                continue
            try:
                resolved = cand.expanduser().resolve()
            except OSError:
                continue
            if resolved.is_file():
                return resolved
        return None

    env_root = os.environ.get("MUSE_COSYVOICE_ROOT", "").strip()
    root_dir = _first_existing_dir([
        Path(cosyvoice_root) if cosyvoice_root is not None else None,
        Path(env_root) if env_root else None,
        ws / "tts-engines" / "CosyVoice",
        repo_root / "tts-engines" / "CosyVoice",
    ])

    env_model = os.environ.get("MUSE_COSYVOICE_MODEL_DIR", "").strip()
    model_candidates: list[Path | None] = [
        Path(model_dir) if model_dir is not None else None,
        Path(env_model) if env_model else None,
    ]
    if root_dir is not None:
        model_candidates.append(root_dir / "pretrained_models" / "Fun-CosyVoice3-0.5B")
        pretrained = root_dir / "pretrained_models"
        if pretrained.is_dir():
            for sub in sorted(pretrained.iterdir()):
                if sub.is_dir() and any((sub / cfg).is_file() for cfg in ("cosyvoice3.yaml", "cosyvoice2.yaml", "cosyvoice.yaml")):
                    model_candidates.append(sub)
    resolved_model: Path | None = None
    for cand in model_candidates:
        if cand is None:
            continue
        try:
            res = cand.expanduser().resolve()
        except OSError:
            continue
        if res.is_dir() and any((res / cfg).is_file() for cfg in ("cosyvoice3.yaml", "cosyvoice2.yaml", "cosyvoice.yaml")):
            resolved_model = res
            break

    env_pkg = os.environ.get("MUSE_COSYVOICE_PACKAGES_DIR", "").strip()
    resolved_pkg = _first_existing_dir([
        Path(packages_dir) if packages_dir is not None else None,
        Path(env_pkg) if env_pkg else None,
        ws / "tts-engines" / "cosy-venv" / "Lib" / "site-packages",
        repo_root / "tts-engines" / "cosy-venv" / "Lib" / "site-packages",
    ])

    persona_key = (
        str(voice_persona or os.environ.get("MUSE_COSYVOICE_PERSONA") or "energetic_host")
        .strip()
        .lower()
    )
    if persona_key not in VOICE_PERSONAS:
        persona_key = "energetic_host"

    env_prompt = os.environ.get("MUSE_COSYVOICE_PROMPT_WAV", "").strip()
    prompt_candidates: list[Path | None] = [
        Path(prompt_wav) if prompt_wav is not None else None,
        Path(env_prompt) if env_prompt else None,
    ]
    if root_dir is not None:
        for rel in VOICE_PERSONAS[persona_key]:
            prompt_candidates.append(root_dir / rel)
        prompt_candidates.extend([
            root_dir / "voice-samples" / "04_confident_allure.wav",
            root_dir / "asset" / "zero_shot_prompt.wav",
        ])
    resolved_prompt = _first_existing_file(prompt_candidates)

    env_py = os.environ.get("MUSE_COSYVOICE_PYTHON", "").strip()
    resolved_py = _first_existing_file([
        Path(python_executable) if python_executable is not None else None,
        Path(env_py) if env_py else None,
        Path(sys.executable),
    ])

    win_only_pkg = (
        os.name != "nt"
        and resolved_pkg is not None
        and (resolved_pkg / "torch" / "lib" / "torch_cpu.dll").is_file()
        and not (resolved_pkg / "torch" / "lib" / "libtorch_cpu.so").is_file()
    )
    ready = (
        all(x is not None for x in (root_dir, resolved_model, resolved_pkg, resolved_prompt, resolved_py))
        and not win_only_pkg
    )
    return {
        "ready": ready,
        "voice_persona": persona_key,
        "cosyvoice_root": root_dir,
        "model_dir": resolved_model,
        "packages_dir": resolved_pkg,
        "prompt_wav": resolved_prompt,
        "python_executable": resolved_py,
    }


def trim_and_normalize_pcm16(
    samples: Sequence[float],
    sample_rate: int,
    *,
    silence_threshold: float = 0.0025,
    lead_pad_ms: int = 35,
    tail_pad_ms: int = 55,
    target_peak: float = 0.85,
) -> bytes:
    """Trim dead leading/trailing silence, normalize peak gently, and encode 16-bit LE PCM."""
    n = len(samples)
    if n == 0 or sample_rate <= 0:
        return b""
    try:
        from muse.native_dsp import trim_and_normalize_pcm16_fast

        fast = trim_and_normalize_pcm16_fast(
            samples,
            sample_rate,
            silence_threshold=silence_threshold,
            lead_pad_ms=lead_pad_ms,
            tail_pad_ms=tail_pad_ms,
            target_peak=target_peak,
        )
        if fast is not None:
            return fast
    except Exception:
        pass
    first = 0
    while first < n and abs(float(samples[first])) < silence_threshold:
        first += 1
    last = n - 1
    while last > first and abs(float(samples[last])) < silence_threshold:
        last -= 1
    if first >= n:
        trimmed = list(samples)
    else:
        lead = int(round(sample_rate * (max(0, lead_pad_ms) / 1000.0)))
        tail = int(round(sample_rate * (max(0, tail_pad_ms) / 1000.0)))
        start = max(0, first - lead)
        end = min(n, last + 1 + tail)
        trimmed = [float(samples[i]) for i in range(start, end)]

    peak = max((abs(v) for v in trimmed), default=0.0)
    scale = (target_peak / peak) if peak > 0.02 else 1.0
    pcm = bytearray(len(trimmed) * 2)
    for idx, val in enumerate(trimmed):
        clamped = max(-1.0, min(1.0, val * scale))
        struct.pack_into("<h", pcm, idx * 2, int(round(clamped * 32767.0)))
    return bytes(pcm)


def shape_and_encode_pcm16(
    samples: Sequence[float],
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
) -> bytes:
    """RMS-anchored expressive dynamic shaping with warm tanh soft-clip and click-free fades.

    Unlike flat peak normalization (which squashes quiet intimate beats up to the same
    loudness as climactic beats), anchoring to active RMS + ``gain_db`` preserves real
    emotional crescendo and dynamic contrast across beats while preventing clipping.
    """
    n = len(samples)
    if n == 0 or sample_rate <= 0:
        return b""
    try:
        from muse.native_dsp import shape_and_encode_pcm16_fast

        fast = shape_and_encode_pcm16_fast(
            samples,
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
        if fast is not None:
            return fast
    except Exception:
        pass
    first = 0
    while first < n and abs(float(samples[first])) < silence_threshold:
        first += 1
    last = n - 1
    while last > first and abs(float(samples[last])) < silence_threshold:
        last -= 1
    if first >= n:
        trimmed = [float(v) for v in samples]
    else:
        lead = int(round(sample_rate * (max(0, lead_pad_ms) / 1000.0)))
        tail = int(round(sample_rate * (max(0, tail_pad_ms) / 1000.0)))
        start = max(0, first - lead)
        end = min(n, last + 1 + tail)
        trimmed = [float(samples[i]) for i in range(start, end)]

    m = len(trimmed)
    if m == 0:
        return b""

    active_sq = [v * v for v in trimmed if abs(v) >= 0.008]
    if active_sq:
        rms = math.sqrt(sum(active_sq) / len(active_sq))
    else:
        rms = math.sqrt(sum(v * v for v in trimmed) / m)
    target_rms = math.pow(10.0, (float(target_rms_dbfs) + float(gain_db)) / 20.0)
    scale = (target_rms / rms) if rms > 1e-4 else 1.0
    scale = max(0.35, min(3.2, scale))

    knee = max(0.5, min(0.88, float(soft_knee)))
    ceil_val = max(knee + 0.02, min(0.96, float(ceiling)))
    headroom = ceil_val - knee

    fade_in_n = min(m // 3, int(round(sample_rate * (max(0, fade_in_ms) / 1000.0))))
    fade_out_n = min(m // 3, int(round(sample_rate * (max(0, fade_out_ms) / 1000.0))))

    pcm = bytearray(m * 2)
    for idx, raw_v in enumerate(trimmed):
        v = raw_v * scale
        av = abs(v)
        if av > knee:
            shaped_mag = knee + headroom * math.tanh((av - knee) / headroom)
            v = shaped_mag if v >= 0.0 else -shaped_mag
        if fade_in_n > 1 and idx < fade_in_n:
            w = 0.5 * (1.0 - math.cos(math.pi * idx / float(fade_in_n)))
            v *= w
        if fade_out_n > 1 and idx >= m - fade_out_n:
            rem = (m - 1) - idx
            w = 0.5 * (1.0 - math.cos(math.pi * rem / float(fade_out_n)))
            v *= w
        clamped = max(-1.0, min(1.0, v))
        struct.pack_into("<h", pcm, idx * 2, int(round(clamped * 32767.0)))
    return bytes(pcm)


_WORKER_SCRIPT = r'''
import json
import math
import os
import struct
import sys
import time
import wave
from pathlib import Path

payload_path = Path(sys.argv[1])
cfg = json.loads(payload_path.read_text(encoding="utf-8"))

os.environ.setdefault("MODELSCOPE_OFFLINE", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost,::1")

pkg_dir = Path(cfg["packages_dir"])
cosy_root = Path(cfg["cosyvoice_root"])
matcha_dir = cosy_root / "third_party" / "Matcha-TTS"
for extra in (str(pkg_dir), str(cosy_root), str(matcha_dir)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

venv_root = pkg_dir.parents[1] if len(pkg_dir.parents) >= 2 else pkg_dir.parent
bin_parts = [str(venv_root / "Library" / "bin"), str(venv_root / "Scripts")]
existing_path = os.environ.get("PATH", "")
os.environ["PATH"] = os.pathsep.join([p for p in bin_parts if Path(p).is_dir()] + [existing_path])

import torch
import numpy as _np
from cosyvoice.cli.cosyvoice import AutoModel

def _load_worker_native_dsp():
    import ctypes, tempfile
    lib_name = "muse_native_dsp.dll" if os.name == "nt" else "libmuse_native_dsp.so"
    for cand in (
        Path(os.environ.get("MUSE_NATIVE_DSP_LIB", "")) if os.environ.get("MUSE_NATIVE_DSP_LIB") else None,
        Path(tempfile.gettempdir()) / "muse-cargo-target" / "release" / lib_name,
    ):
        if cand is not None and cand.is_file():
            try:
                lib = ctypes.CDLL(str(cand))
                lib.muse_shape_and_encode_pcm16_f32.argtypes = [
                    ctypes.POINTER(ctypes.c_float), ctypes.c_size_t, ctypes.c_int,
                    ctypes.c_double, ctypes.c_int, ctypes.c_int,
                    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                    ctypes.c_int, ctypes.c_int,
                    ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t,
                ]
                lib.muse_shape_and_encode_pcm16_f32.restype = ctypes.c_size_t
                return lib, ctypes
            except OSError:
                return None, None
    return None, None

_NATIVE_DSP_LIB, _NATIVE_CTYPES = _load_worker_native_dsp()

def _shape_and_write_pcm16(float_samples, sr, out_path, gain_db=0.0):
    arr = _np.ascontiguousarray(_np.asarray(float_samples, dtype=_np.float32).reshape(-1))
    n = int(arr.size)
    if n <= 0:
        raise RuntimeError("CosyVoice returned empty audio tensor")
    if _NATIVE_DSP_LIB is not None and _NATIVE_CTYPES is not None:
        out_buf = _np.empty(n, dtype="<i2")
        m = int(_NATIVE_DSP_LIB.muse_shape_and_encode_pcm16_f32(
            arr.ctypes.data_as(_NATIVE_CTYPES.POINTER(_NATIVE_CTYPES.c_float)),
            n, int(sr), 0.0020, 28, 48, -18.5, float(gain_db), 0.78, 0.89, 8, 12,
            out_buf.ctypes.data_as(_NATIVE_CTYPES.POINTER(_NATIVE_CTYPES.c_int16)), n,
        ))
        pcm_bytes = out_buf[:m].tobytes()
    else:
        arr64 = arr.astype(_np.float64)
        nz = _np.flatnonzero(_np.abs(arr64) >= 0.0020)
        if nz.size == 0:
            trimmed = arr64
        else:
            lead = int(round(sr * 0.028))
            tail = int(round(sr * 0.048))
            trimmed = arr64[max(0, int(nz[0]) - lead):min(n, int(nz[-1]) + 1 + tail)]
        m = int(trimmed.size)
        active = trimmed[_np.abs(trimmed) >= 0.008]
        rms = float(_np.sqrt(_np.mean(active * active))) if active.size > 0 else float(_np.sqrt(_np.mean(trimmed * trimmed)))
        target_rms = math.pow(10.0, (-18.5 + float(gain_db)) / 20.0)
        scale = max(0.35, min(3.2, (target_rms / rms) if rms > 1e-4 else 1.0))
        knee, ceil_val = 0.78, 0.89
        headroom = ceil_val - knee
        v = trimmed * scale
        av = _np.abs(v)
        over = av > knee
        if _np.any(over):
            shaped = knee + headroom * _np.tanh((av[over] - knee) / headroom)
            v[over] = _np.where(v[over] >= 0.0, shaped, -shaped)
        fade_in_n = min(m // 3, int(round(sr * 0.008)))
        fade_out_n = min(m // 3, int(round(sr * 0.012)))
        if fade_in_n > 1:
            v[:fade_in_n] *= 0.5 * (1.0 - _np.cos(math.pi * _np.arange(fade_in_n, dtype=_np.float64) / float(fade_in_n)))
        if fade_out_n > 1:
            v[m - fade_out_n:] *= 0.5 * (1.0 - _np.cos(math.pi * _np.arange(fade_out_n - 1, -1, -1, dtype=_np.float64) / float(fade_out_n)))
        _np.clip(v, -1.0, 1.0, out=v)
        pcm_bytes = _np.rint(v * 32767.0).astype("<i2").tobytes()
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm_bytes)
    return round(m / float(sr), 4)

t0 = time.perf_counter()
model = AutoModel(model_dir=str(cfg["model_dir"]))
load_sec = round(time.perf_counter() - t0, 3)
sr = int(model.sample_rate)
default_prompt_wav = str(cfg["prompt_wav"])

# Auto-crop overly long (>5.2s) reference WAVs to a crisp 4.5s voiceprint slice inside temp dir
# so multi-speaker CosyVoice3 conditioning stays fast without losing voice timbre.
_prompt_cache = {}
_work_dir = Path(cfg["report_path"]).parent

def _prepare_prompt_wav(raw_prompt_str):
    if raw_prompt_str in _prompt_cache:
        return _prompt_cache[raw_prompt_str]
    src = Path(raw_prompt_str)
    try:
        with wave.open(str(src), "rb") as wf:
            p_sr = wf.getframerate()
            p_ch = wf.getnchannels()
            p_sw = wf.getsampwidth()
            p_n = wf.getnframes()
            dur = p_n / float(max(1, p_sr))
            if dur > 5.2 and p_sw == 2:
                # Skip tiny leading silence (0.25s) and keep 4.5s clean core
                start_f = min(p_n - 1, int(p_sr * 0.25))
                keep_f = min(p_n - start_f, int(p_sr * 4.5))
                wf.setpos(start_f)
                cropped_raw = wf.readframes(keep_f)
                cropped_path = _work_dir / f"_prompt_crop_{len(_prompt_cache)}.wav"
                with wave.open(str(cropped_path), "wb") as owf:
                    owf.setnchannels(p_ch)
                    owf.setsampwidth(p_sw)
                    owf.setframerate(p_sr)
                    owf.writeframes(cropped_raw)
                _prompt_cache[raw_prompt_str] = str(cropped_path)
                return str(cropped_path)
    except (OSError, wave.Error):
        # Fallback for IEEE float32 WAV samples (e.g. voice-samples/01..04.wav)
        try:
            import soundfile as sf
            data, p_sr = sf.read(str(src), dtype="float32", always_2d=False)
            p_n = len(data)
            dur = p_n / float(max(1, p_sr))
            if dur > 5.2:
                start_f = min(p_n - 1, int(p_sr * 0.25))
                end_f = min(p_n, start_f + int(p_sr * 4.5))
                cropped_path = _work_dir / f"_prompt_crop_{len(_prompt_cache)}.wav"
                sf.write(str(cropped_path), data[start_f:end_f], p_sr, subtype="PCM_16")
                _prompt_cache[raw_prompt_str] = str(cropped_path)
                return str(cropped_path)
        except (OSError, RuntimeError, ValueError, ImportError) as crop_err:
            sys.stderr.write(f"[cosyvoice-worker] prompt crop skipped: {crop_err}\n")
        _prompt_cache[raw_prompt_str] = raw_prompt_str
        return raw_prompt_str
    _prompt_cache[raw_prompt_str] = raw_prompt_str
    return raw_prompt_str

results = []
for job in cfg["jobs"]:
    t_seg = time.perf_counter()
    job_prompt = _prepare_prompt_wav(str(job.get("prompt_wav") or default_prompt_wav))
    job_speed = float(job.get("speed", 1.0))
    job_text_frontend = bool(job.get("text_frontend", True))
    job_gain_db = float(job.get("gain_db", 0.0))
    chunks = []
    for item in model.inference_instruct2(
        str(job["text"]),
        str(job["instruct"]),
        job_prompt,
        stream=False,
        speed=job_speed,
        text_frontend=job_text_frontend,
    ):
        speech = item.get("tts_speech")
        if speech is not None:
            chunks.append(speech.detach().cpu())
    if not chunks:
        raise RuntimeError(f"CosyVoice produced no speech chunks for beat {job['index']}")
    wav_tensor = torch.cat(chunks, dim=1) if len(chunks) > 1 else chunks[0]
    mono = wav_tensor.mean(dim=0) if wav_tensor.ndim > 1 and wav_tensor.shape[0] > 1 else wav_tensor.reshape(-1)
    dur_s = _shape_and_write_pcm16(mono.detach().cpu().numpy(), sr, Path(job["output_wav"]), gain_db=job_gain_db)
    results.append({
        "index": int(job["index"]),
        "duration_seconds": dur_s,
        "synth_seconds": round(time.perf_counter() - t_seg, 3),
        "speed": job_speed,
        "gain_db": job_gain_db,
        "text_frontend": job_text_frontend,
    })

report = {"status": "completed", "sample_rate": sr, "load_seconds": load_sec, "jobs": results}
Path(cfg["report_path"]).write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
'''


def synthesize_segments_with_cosyvoice3(
    segment_payload: Sequence[Mapping[str, Any]],
    output_wav: str | Path,
    *,
    workspace: str | Path,
    language: str = "zh-CN",
    cosyvoice_root: str | Path | None = None,
    model_dir: str | Path | None = None,
    packages_dir: str | Path | None = None,
    prompt_wav: str | Path | None = None,
    voice_persona: str | None = None,
    energy_profile: str | None = None,
    expressive_director: bool = True,
    enable_control_tokens: bool = True,
    python_executable: str | Path | None = None,
    cache: Any | None = None,
    timeout_seconds: float = 900.0,
    runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Synthesize ordered narration segments using local Fun-CosyVoice3 in one warm batch."""
    from muse.video_scene_cache import build_tts_segment_cache_key, file_stat_fingerprint

    lang_norm = str(language or "zh-CN").strip().lower()
    resolved_profile = resolve_energy_profile(energy_profile, language=lang_norm)
    effective_persona = (
        voice_persona
        or os.environ.get("MUSE_COSYVOICE_PERSONA", "").strip()
        or resolve_default_persona_for_profile(resolved_profile, language=lang_norm)
    )
    paths = resolve_cosyvoice_paths(
        workspace,
        cosyvoice_root=cosyvoice_root,
        model_dir=model_dir,
        packages_dir=packages_dir,
        prompt_wav=prompt_wav,
        voice_persona=effective_persona,
        python_executable=python_executable,
    )
    if not paths["ready"]:
        raise CosyVoiceTTSError(
            "local CosyVoice3 assets are incomplete: "
            f"root={paths['cosyvoice_root']}, model={paths['model_dir']}, "
            f"packages={paths['packages_dir']}, prompt={paths['prompt_wav']}"
        )

    out_path = Path(output_wav).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    model_fp = (
        f"{Path(paths['model_dir']).name}:"
        f"{paths['voice_persona']}:"
        f"{file_stat_fingerprint(Path(paths['prompt_wav']))}"
    )

    active_beats: list[dict[str, Any]] = []
    scene_count = 0
    director_plan: dict[str, Any] | None = None

    if expressive_director:
        director_plan = direct_narration_script(
            segment_payload,
            language=lang_norm,
            energy_profile=resolved_profile,
            enable_control_tokens=enable_control_tokens,
        )
        scene_count = int(director_plan["scene_count"])
        for beat_idx, beat in enumerate(director_plan["beats"], start=1):
            spoken_text = str(beat["spoken_text"]).strip()
            instruct = str(beat["instruct"])
            speed = float(beat["speed"])
            gain_db = float(beat["gain_db"])
            pause_ms = max(0, int(beat["pause_after_ms"]))
            use_text_frontend = not bool(beat["has_control_tokens"])
            beat_persona = str(beat.get("voice_persona") or paths["voice_persona"]).strip().lower()
            beat_prompt_wav = resolve_persona_prompt_wav(
                paths["cosyvoice_root"],
                beat_persona,
                Path(paths["prompt_wav"]),
            )
            beat_pan = float(beat.get("stereo_pan", 0.0) or 0.0)
            beat_model_fp = (
                f"{Path(paths['model_dir']).name}:"
                f"{beat_persona}:"
                f"{file_stat_fingerprint(beat_prompt_wav)}"
            )
            cache_key = build_tts_segment_cache_key(
                engine=COSYVOICE_ENGINE_ID,
                model_fingerprint=beat_model_fp,
                language=lang_norm,
                text=(
                    f"{instruct}\n{spoken_text}\n"
                    f"spd={speed:.3f}|gain={gain_db:.2f}|tf={int(use_text_frontend)}"
                ),
                pause_after_ms=pause_ms,
                quality="expressive_v5",
            )
            active_beats.append({
                "index": beat_idx,
                "scene_index": int(beat["scene_index"]),
                "speaker": str(beat.get("speaker") or ""),
                "speaker_name": str(beat.get("speaker_name") or ""),
                "voice_persona": beat_persona,
                "prompt_wav": str(beat_prompt_wav),
                "stereo_pan": beat_pan,
                "intent": str(beat["intent"]),
                "text": spoken_text,
                "instruct": instruct,
                "speed": speed,
                "gain_db": gain_db,
                "pause_after_ms": pause_ms,
                "text_frontend": use_text_frontend,
                "cache_key": cache_key,
            })
    else:
        for idx, item in enumerate(segment_payload, start=1):
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            scene_count += 1
            pause_ms = max(0, int(item.get("pause_after_ms", 240)))
            instruct = resolve_cosyvoice_instruct(
                language=lang_norm,
                role=item.get("role"),
                custom_instruct=item.get("tts_instruct"),
            )
            speed = float(item.get("speed", 1.0))
            gain_db = float(item.get("gain_db", 0.0))
            use_text_frontend = not has_cosyvoice_control_tokens(text)
            beat_persona = str(item.get("voice_persona") or paths["voice_persona"]).strip().lower()
            beat_prompt_wav = resolve_persona_prompt_wav(
                paths["cosyvoice_root"],
                beat_persona,
                Path(paths["prompt_wav"]),
            )
            beat_pan = float(item.get("stereo_pan", 0.0) or 0.0)
            beat_model_fp = (
                f"{Path(paths['model_dir']).name}:"
                f"{beat_persona}:"
                f"{file_stat_fingerprint(beat_prompt_wav)}"
            )
            cache_key = build_tts_segment_cache_key(
                engine=COSYVOICE_ENGINE_ID,
                model_fingerprint=beat_model_fp,
                language=lang_norm,
                text=(
                    f"{instruct}\n{text}\n"
                    f"spd={speed:.3f}|gain={gain_db:.2f}|tf={int(use_text_frontend)}"
                ),
                pause_after_ms=pause_ms,
                quality="instruct2_v1",
            )
            active_beats.append({
                "index": len(active_beats) + 1,
                "scene_index": scene_count,
                "speaker": str(item.get("speaker") or ""),
                "speaker_name": str(item.get("speaker_name") or ""),
                "voice_persona": beat_persona,
                "prompt_wav": str(beat_prompt_wav),
                "stereo_pan": beat_pan,
                "intent": str(item.get("role") or "default"),
                "text": text,
                "instruct": instruct,
                "speed": speed,
                "gain_db": gain_db,
                "pause_after_ms": pause_ms,
                "text_frontend": use_text_frontend,
                "cache_key": cache_key,
            })

    if not active_beats:
        raise CosyVoiceTTSError("CosyVoice3 synthesis received no speakable segments")

    pcm_chunks: list[bytes] = []
    scene_start_end: dict[int, list[float]] = {}
    beat_timings: list[dict[str, Any]] = []
    sample_rate: int | None = None
    channels = 1
    sample_width = 2
    cursor = 0.0
    cache_hits = 0
    cache_misses = 0
    worker_report: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="muse_cosyvoice_segs_") as seg_tmp:
        tmp_dir = Path(seg_tmp)
        beat_paths: dict[int, Path] = {}
        miss_jobs: list[dict[str, Any]] = []
        miss_key_by_idx: dict[int, str] = {}

        for beat in active_beats:
            idx = int(beat["index"])
            seg_wav = tmp_dir / f"beat_{idx:03d}.wav"
            beat_paths[idx] = seg_wav
            hit = (
                cache.get("tts_segments", beat["cache_key"], seg_wav, primary_ext=".wav")
                if cache is not None
                else None
            )
            if hit is not None and seg_wav.is_file() and seg_wav.stat().st_size >= 44:
                cache_hits += 1
            else:
                cache_misses += 1
                miss_key_by_idx[idx] = beat["cache_key"]
                miss_jobs.append({
                    "index": idx,
                    "text": beat["text"],
                    "instruct": beat["instruct"],
                    "prompt_wav": beat["prompt_wav"],
                    "speed": beat["speed"],
                    "gain_db": beat["gain_db"],
                    "text_frontend": beat["text_frontend"],
                    "output_wav": str(seg_wav),
                })

        if miss_jobs:
            worker_file = tmp_dir / "_cosy_worker.py"
            payload_file = tmp_dir / "_cosy_jobs.json"
            report_file = tmp_dir / "_cosy_report.json"
            worker_file.write_text(_WORKER_SCRIPT, encoding="utf-8")
            payload_file.write_text(
                json.dumps(
                    {
                        "cosyvoice_root": str(paths["cosyvoice_root"]),
                        "model_dir": str(paths["model_dir"]),
                        "packages_dir": str(paths["packages_dir"]),
                        "prompt_wav": str(paths["prompt_wav"]),
                        "report_path": str(report_file),
                        "jobs": miss_jobs,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cmd = [str(paths["python_executable"]), str(worker_file), str(payload_file)]
            try:
                completed = runner(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=max(30.0, float(timeout_seconds)),
                    check=False,
                    **no_console_window_kwargs(),
                )
            except FileNotFoundError as exc:
                raise CosyVoiceTTSError(f"CosyVoice3 Python runtime not found: {paths['python_executable']}") from exc
            except subprocess.TimeoutExpired as exc:
                raise CosyVoiceTTSError(f"CosyVoice3 batch synthesis timed out after {timeout_seconds:g}s") from exc

            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "no diagnostic output").strip()
                raise CosyVoiceTTSError(
                    f"CosyVoice3 worker exited with code {completed.returncode}: {detail[-1200:]}"
                )
            if report_file.is_file():
                try:
                    worker_report = json.loads(report_file.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise CosyVoiceTTSError(f"CosyVoice3 report unreadable: {exc}") from exc

            for job in miss_jobs:
                idx = int(job["index"])
                seg_wav = beat_paths[idx]
                if not seg_wav.is_file() or seg_wav.stat().st_size < 44:
                    raise CosyVoiceTTSError(f"CosyVoice3 did not generate valid WAV for beat {idx}")
                if cache is not None:
                    cache.put(
                        "tts_segments",
                        miss_key_by_idx[idx],
                        seg_wav,
                        primary_ext=".wav",
                        metadata={
                            "engine": COSYVOICE_ENGINE_ID,
                            "language": lang_norm,
                            "voice_persona": paths["voice_persona"],
                            "energy_profile": resolved_profile,
                        },
                    )

        use_stereo_stage = any(abs(float(b.get("stereo_pan", 0.0) or 0.0)) > 0.01 for b in active_beats)
        out_channels = 2 if use_stereo_stage else 1

        for beat in active_beats:
            idx = int(beat["index"])
            s_idx = int(beat["scene_index"])
            pause_ms = int(beat["pause_after_ms"])
            seg_wav = beat_paths[idx]
            with wave.open(str(seg_wav), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                raw = wf.readframes(wf.getnframes())
            if sample_rate is None:
                sample_rate, channels, sample_width = sr, ch, sw
            elif sr != sample_rate or ch != channels or sw != sample_width:
                raise CosyVoiceTTSError(
                    f"CosyVoice3 beat {idx} format mismatch: {sr}Hz/{ch}ch/{sw}B vs {sample_rate}Hz"
                )
            speech_dur = len(raw) / float(sample_rate * channels * sample_width)
            if use_stereo_stage and channels == 1 and sample_width == 2:
                staged_raw = encode_stereo_panned_pcm16(raw, pan=float(beat.get("stereo_pan", 0.0) or 0.0))
                eff_ch = 2
            else:
                staged_raw = raw
                eff_ch = channels
                out_channels = eff_ch
            pause_frames = int(round(sample_rate * (pause_ms / 1000.0)))
            silence = b"\x00" * (pause_frames * eff_ch * sample_width)
            pcm_chunks.append(staged_raw)
            if silence:
                pcm_chunks.append(silence)
            beat_dur = speech_dur + (pause_frames / float(sample_rate))
            b_start = cursor
            b_end = cursor + beat_dur
            beat_timings.append({
                "beat_index": idx,
                "scene_index": s_idx,
                "speaker": beat.get("speaker", ""),
                "speaker_name": beat.get("speaker_name", ""),
                "voice_persona": beat.get("voice_persona", ""),
                "stereo_pan": beat.get("stereo_pan", 0.0),
                "intent": beat["intent"],
                "speed": beat["speed"],
                "gain_db": beat["gain_db"],
                "text_frontend": beat["text_frontend"],
                "start_seconds": round(b_start, 3),
                "end_seconds": round(b_end, 3),
                "duration_seconds": round(beat_dur, 3),
            })
            if s_idx not in scene_start_end:
                scene_start_end[s_idx] = [b_start, b_end]
            else:
                scene_start_end[s_idx][1] = b_end
            cursor = b_end

    if not pcm_chunks or sample_rate is None:
        raise CosyVoiceTTSError("CosyVoice3 synthesis produced no audio frames")

    timed_segments: list[dict[str, Any]] = []
    for s_idx in range(1, scene_count + 1):
        bounds = scene_start_end.get(s_idx)
        if bounds is None:
            continue
        start_s, end_s = bounds
        timed_segments.append({
            "start_seconds": round(start_s, 3),
            "end_seconds": round(end_s, 3),
            "duration_seconds": round(max(0.05, end_s - start_s), 3),
        })

    with wave.open(str(out_path), "wb") as out_wf:
        out_wf.setnchannels(out_channels)
        out_wf.setsampwidth(sample_width)
        out_wf.setframerate(sample_rate)
        for chunk in pcm_chunks:
            out_wf.writeframes(chunk)

    distinct_personas = sorted({str(b.get("voice_persona") or "") for b in active_beats if b.get("voice_persona")})
    return {
        "engine": COSYVOICE_ENGINE_ID,
        "model_repo": f"local/{Path(paths['model_dir']).name}",
        "model_revision": "local-offline",
        "license": COSYVOICE_LICENSE,
        "model": str(paths["model_dir"]),
        "prompt_wav": str(paths["prompt_wav"]),
        "voice_persona": paths["voice_persona"],
        "voice_personas_used": distinct_personas,
        "stereo_soundstage": bool(use_stereo_stage),
        "channels": out_channels,
        "energy_profile": resolved_profile,
        "expressive_director": {
            "enabled": bool(expressive_director),
            "energy_profile": resolved_profile,
            "voice_persona": paths["voice_persona"],
            "beat_count": len(active_beats),
            "intent_sequence": [b["intent"] for b in active_beats],
            "speed_range": director_plan["speed_range"] if director_plan else [1.0, 1.0],
            "gain_db_range": director_plan["gain_db_range"] if director_plan else [0.0, 0.0],
            "control_token_beats": sum(1 for b in active_beats if not b["text_frontend"]),
            "beats": beat_timings,
        },
        "sample_rate": sample_rate,
        "segments": timed_segments,
        "tts_worker_count": 1,
        "load_seconds": worker_report.get("load_seconds"),
        "cache_stats": {
            "enabled": bool(cache is not None and getattr(cache, "enabled", False)),
            "hits": cache_hits,
            "misses": cache_misses,
        },
    }
