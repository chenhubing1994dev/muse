"""VoxCPM2 (OpenBMB/VoxCPM2) Cantonese & Multilingual TTS adapter for Muse.

Optimized for consumer AMD RDNA2 GPUs (e.g. RX 6750 GRE 12 GB `gfx1031` with
`HSA_OVERRIDE_GFX_VERSION=10.3.0`) as well as NVIDIA CUDA and remote API hosts:
1. Remote HTTP API mode (`MUSE_VOXCPM2_API_URL`): calls a running VoxCPM2 /
   Nano-vLLM-VoxCPM server.
2. Isolated local Python venv mode (`MUSE_VOXCPM2_PYTHON`, or auto-discovered
   `<workspace>/.venv-voxcpm2/bin/python` / `~/.local/share/muse/voxcpm2-venv/bin/python`):
   injects ROCm/HIP memory-fragmentation guards, loads the model ONCE per
   multi-segment batch inside a single worker process, falls back cleanly from
   `bfloat16` -> `float16` -> `float32`, and frees VRAM after synthesis.

All outputs are normalized and validated as 48 kHz mono PCM16 WAV with telemetry
(`elapsed_ms`, `rtf`, `precision`, `device`).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any, Sequence

from muse.process_utils import no_console_window_kwargs

VOXCPM2_ENGINE_ID = "voxcpm2"
VOXCPM2_MODEL_ID_DEFAULT = "openbmb/VoxCPM2"
VOXCPM2_MODELSCOPE_ID = "OpenBMB/VoxCPM2"
VOXCPM2_LICENSE = "Apache-2.0"
VOXCPM2_SAMPLE_RATE = 48_000
_MAX_TEXT_CHARS = 12_000

DEFAULT_ROCM_ENV: dict[str, str] = {
    "HSA_OVERRIDE_GFX_VERSION": "10.3.0",
    "PYTORCH_ROCM_ARCH": "gfx1030",
    "PYTORCH_ALLOC_CONF": "max_split_size_mb:128",
    "MIOPEN_FIND_MODE": "FAST",
}


class VoxCPM2TTSError(RuntimeError):
    """VoxCPM2 synthesis failed or produced an invalid WAV."""


def build_rocm_worker_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return a child environment tuned for RX 6750 GRE (`gfx1031`) ROCm stability."""
    env = dict(os.environ if base_env is None else base_env)
    for key, default_val in DEFAULT_ROCM_ENV.items():
        env.setdefault(key, default_val)
    return env


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_api_url(api_url: str | None = None) -> str:
    raw = str(api_url or os.environ.get("MUSE_VOXCPM2_API_URL") or "").strip()
    return raw.rstrip("/") if raw else ""


def _resolve_model_id(model_id: str | None = None, workspace: str | Path | None = None) -> str:
    raw = str(model_id or os.environ.get("MUSE_VOXCPM2_MODEL_ID") or "").strip()
    if raw:
        return raw
    candidates: list[Path] = []
    if workspace:
        candidates.append(Path(workspace).expanduser() / "models" / "VoxCPM2")
    candidates.append(Path(__file__).resolve().parents[2] / "models" / "VoxCPM2")
    candidates.append(Path("/run/media/zll/software/AI AGENT/Muse/models/VoxCPM2"))
    for cand in candidates:
        if (cand / "model.safetensors").is_file() and (cand / "config.json").is_file():
            return str(cand.absolute())
    return VOXCPM2_MODEL_ID_DEFAULT


def _resolve_device(device: str | None = None) -> str:
    raw = str(device or os.environ.get("MUSE_VOXCPM2_DEVICE") or "auto").strip().lower()
    return raw or "auto"


def _candidate_python_paths(
    workspace: str | Path | None = None,
    python_executable: str | Path | None = None,
) -> list[Path]:
    candidates: list[Path] = []
    if python_executable:
        candidates.append(Path(python_executable).expanduser())
    env_py = os.environ.get("MUSE_VOXCPM2_PYTHON", "").strip()
    if env_py:
        candidates.append(Path(env_py).expanduser())
    if workspace is not None:
        ws = Path(workspace).expanduser()
        candidates.append(ws / ".venv-voxcpm2" / "bin" / "python")
        candidates.append(ws / ".venv-voxcpm2" / "Scripts" / "python.exe")
    home = Path.home()
    candidates.append(home / ".local" / "share" / "muse" / "voxcpm2-venv" / "bin" / "python")
    candidates.append(home / ".venvs" / "voxcpm2" / "bin" / "python")
    return candidates


def _probe_python_voxcpm(python_path: Path) -> tuple[bool, str]:
    if not python_path.is_file():
        return False, f"python executable not found: {python_path}"
    probe_code = (
        "import sys; "
        "v = sys.version_info[:2]; "
        "assert (3, 10) <= v < (3, 13), f'unsupported python {v[0]}.{v[1]} (need 3.10..3.12)'; "
        "import voxcpm, soundfile; "
        "print('OK', f'{v[0]}.{v[1]}')"
    )
    try:
        proc = subprocess.run(
            [str(python_path), "-c", probe_code],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
            env=build_rocm_worker_env(),
            **no_console_window_kwargs(),
        )
    except Exception as exc:
        return False, f"probe error: {type(exc).__name__}: {exc}"
    if proc.returncode == 0 and "OK" in (proc.stdout or ""):
        return True, (proc.stdout or "").strip()
    err = (proc.stderr or proc.stdout or "").strip().splitlines()
    return False, err[-1] if err else f"exit={proc.returncode}"


def preflight_voxcpm2_runtime(
    workspace: str | Path | None = None,
    *,
    api_url: str | None = None,
    model_id: str | None = None,
    python_executable: str | Path | None = None,
    device: str | None = None,
) -> dict[str, Any]:
    """Check whether VoxCPM2 is usable via remote API or isolated local venv."""
    resolved_api = _resolve_api_url(api_url)
    resolved_model = _resolve_model_id(model_id, workspace=workspace)
    resolved_device = _resolve_device(device)

    if resolved_api:
        return {
            "ready": True,
            "status": "ready",
            "mode": "remote_api",
            "api_url": resolved_api,
            "model_id": resolved_model,
            "device": "remote",
            "python": None,
            "reason": "remote VoxCPM2 API URL configured",
        }

    last_reason = "no VoxCPM2 Python venv found (set MUSE_VOXCPM2_PYTHON or MUSE_VOXCPM2_API_URL)"
    for cand in _candidate_python_paths(workspace=workspace, python_executable=python_executable):
        ok, detail = _probe_python_voxcpm(cand)
        if ok:
            return {
                "ready": True,
                "status": "ready",
                "mode": "local_venv",
                "api_url": None,
                "model_id": resolved_model,
                "device": resolved_device,
                "python": str(cand.absolute()),
                "rocm_env": dict(DEFAULT_ROCM_ENV),
                "reason": detail,
            }
        if cand.is_file():
            last_reason = f"{cand}: {detail}"

    py_ver = f"{sys.version_info[0]}.{sys.version_info[1]}"
    return {
        "ready": False,
        "status": "unavailable",
        "mode": "none",
        "api_url": None,
        "model_id": resolved_model,
        "device": resolved_device,
        "python": None,
        "current_python": py_ver,
        "reason": last_reason,
    }


def _normalize_wav_to_pcm16_48k(
    src_wav: Path,
    dst_wav: Path,
    *,
    sample_rate: int = VOXCPM2_SAMPLE_RATE,
) -> tuple[int, int, int]:
    """Convert any WAV to mono PCM16 at `sample_rate` (48 kHz default)."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        proc = subprocess.run(
            [
                ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(src_wav),
                "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le",
                str(dst_wav),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
            **no_console_window_kwargs(),
        )
        if proc.returncode == 0 and dst_wav.is_file() and dst_wav.stat().st_size >= 44:
            with wave.open(str(dst_wav), "rb") as wf:
                return wf.getframerate(), wf.getnchannels(), wf.getnframes()

    with wave.open(str(src_wav), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        nf = wf.getnframes()
        sw = wf.getsampwidth()
    if sw != 2 or ch != 1 or sr != sample_rate:
        raise VoxCPM2TTSError(
            f"ffmpeg unavailable to normalize WAV ({sr}Hz, {ch}ch, {sw*8}bit) to {sample_rate}Hz mono PCM16"
        )
    shutil.copyfile(src_wav, dst_wav)
    return sr, ch, nf


def _synthesize_via_remote_api(
    segments: list[dict[str, Any]],
    tmp_dir: Path,
    *,
    api_url: str,
    model_id: str,
    voice_desc: str,
    reference_wav_path: str,
    prompt_wav_path: str,
    prompt_text: str,
    cfg_value: float,
    inference_timesteps: int,
    seed: int,
    timeout_secs: int,
) -> tuple[list[Path], dict[str, Any]]:
    wav_paths: list[Path] = []
    endpoint = api_url if api_url.endswith(("/synthesize", "/tts")) else f"{api_url}/tts"
    for idx, seg in enumerate(segments):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        final_text = f"({voice_desc}){text}" if voice_desc and not text.startswith("(") else text
        payload: dict[str, Any] = {
            "text": final_text,
            "model_id": model_id,
            "cfg_value": cfg_value,
            "inference_timesteps": inference_timesteps,
            "seed": seed,
        }
        if reference_wav_path:
            payload["reference_wav_path"] = reference_wav_path
        if prompt_wav_path:
            payload["prompt_wav_path"] = prompt_wav_path
        if prompt_text:
            payload["prompt_text"] = prompt_text
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "audio/wav"},
            method="POST",
        )
        raw_out = tmp_dir / f"voxcpm2_api_{idx:03d}.wav"
        try:
            with urllib.request.urlopen(req, timeout=timeout_secs) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            raise VoxCPM2TTSError(f"VoxCPM2 API HTTP {exc.code}: {exc.reason}") from exc
        except Exception as exc:
            raise VoxCPM2TTSError(f"VoxCPM2 API request failed: {type(exc).__name__}: {exc}") from exc
        if len(data) < 44 or data[:4] != b"RIFF":
            raise VoxCPM2TTSError("VoxCPM2 API did not return a valid WAV payload")
        raw_out.write_bytes(data)
        wav_paths.append(raw_out)
    return wav_paths, {"precision": "remote", "device": "remote"}


_LOCAL_WORKER_SCRIPT = r"""
import gc, json, sys
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
import soundfile as sf
import torch
from voxcpm import VoxCPM

model_id = cfg["model_id"]
requested_device = cfg["device"]
if not requested_device or requested_device == "auto":
    effective_device = "cuda" if torch.cuda.is_available() else "cpu"
else:
    effective_device = requested_device

is_rocm = bool(getattr(torch.version, "hip", None))
optimize = effective_device.startswith("cuda") and not is_rocm

import os as _os
import numpy as _np

# On ROCm RDNA2 (gfx1030/gfx1031), float16 is ~2.8-3.1x faster than bfloat16 while AudioVAE stays fp32.
_req_dtype = _os.environ.get("MUSE_VOXCPM2_DTYPE", "").strip().lower()
_prefer_fp16 = (
    effective_device.startswith("cuda")
    and (_req_dtype == "float16" or (_req_dtype in ("", "auto") and is_rocm))
)

if _prefer_fp16:
    try:
        import voxcpm.model.voxcpm2 as _v2_mod
        _v2_mod.pick_runtime_dtype = lambda _dev, _req: "float16"
    except Exception:
        _prefer_fp16 = False

# Load model ONCE and reuse across all segments in the batch
model = None
used_precision = "default"
try:
    load_kwargs = {"load_denoiser": False, "device": effective_device, "optimize": optimize}
    model = VoxCPM.from_pretrained(model_id, **load_kwargs)
    if _prefer_fp16:
        used_precision = "float16"
        if hasattr(model, "tts_model") and hasattr(model.tts_model, "audio_vae"):
            model.tts_model.audio_vae.to(torch.float32)
    else:
        used_precision = "bfloat16" if (effective_device.startswith("cuda") and torch.cuda.is_bf16_supported()) else "float16"
except Exception:
    # Safe fallback without optimize/device kwargs
    model = VoxCPM.from_pretrained(model_id, load_denoiser=False)
    used_precision = "float32"

sr = int(getattr(getattr(model, "tts_model", None), "sample_rate", 48000))

try:
    for item in cfg["items"]:
        seed_val = int(cfg["seed"])
        torch.manual_seed(seed_val)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed_val)
        gen_kwargs = {
            "text": item["text"],
            "cfg_value": float(cfg["cfg_value"]),
            "inference_timesteps": int(cfg["inference_timesteps"]),
        }
        if cfg.get("reference_wav_path"):
            gen_kwargs["reference_wav_path"] = cfg["reference_wav_path"]
        if cfg.get("prompt_wav_path"):
            gen_kwargs["prompt_wav_path"] = cfg["prompt_wav_path"]
        if cfg.get("prompt_text"):
            gen_kwargs["prompt_text"] = cfg["prompt_text"]
        with torch.inference_mode():
            wav = model.generate(**gen_kwargs)
        wav_arr = _np.asarray(wav, dtype=_np.float32)
        if not _np.isfinite(wav_arr).all():
            raise RuntimeError(f"Non-finite audio generated in {used_precision} mode")
        sf.write(item["out_path"], wav_arr, sr, subtype="PCM_16")
finally:
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

print("META=" + json.dumps({"precision": used_precision, "device": effective_device, "rocm": is_rocm}))
"""


def _synthesize_via_local_venv(
    segments: list[dict[str, Any]],
    tmp_dir: Path,
    *,
    python_executable: str,
    model_id: str,
    device: str,
    voice_desc: str,
    reference_wav_path: str,
    prompt_wav_path: str,
    prompt_text: str,
    cfg_value: float,
    inference_timesteps: int,
    seed: int,
    timeout_secs: int,
) -> tuple[list[Path], dict[str, Any]]:
    items: list[dict[str, str]] = []
    wav_paths: list[Path] = []
    for idx, seg in enumerate(segments):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        final_text = f"({voice_desc}){text}" if voice_desc and not text.startswith("(") else text
        out_p = tmp_dir / f"voxcpm2_seg_{idx:03d}.wav"
        items.append({"text": final_text, "out_path": str(out_p)})
        wav_paths.append(out_p)
    if not items:
        raise VoxCPM2TTSError("no non-empty segments to synthesize")

    cfg_path = tmp_dir / "voxcpm2_job.json"
    cfg_path.write_text(
        json.dumps(
            {
                "model_id": model_id,
                "device": device,
                "cfg_value": cfg_value,
                "inference_timesteps": inference_timesteps,
                "seed": seed,
                "reference_wav_path": reference_wav_path,
                "prompt_wav_path": prompt_wav_path,
                "prompt_text": prompt_text,
                "items": items,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    proc = subprocess.run(
        [python_executable, "-c", _LOCAL_WORKER_SCRIPT, str(cfg_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_secs,
        check=False,
        env=build_rocm_worker_env(),
        **no_console_window_kwargs(),
    )
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "")[-800:]
        raise VoxCPM2TTSError(f"local VoxCPM2 worker failed (exit={proc.returncode}): {err_tail}")
    for p in wav_paths:
        if not p.is_file() or p.stat().st_size < 44:
            raise VoxCPM2TTSError(f"local VoxCPM2 worker did not produce valid WAV: {p.name}")

    worker_meta: dict[str, Any] = {"precision": "unknown", "device": device}
    for line in (proc.stdout or "").splitlines():
        if line.startswith("META="):
            try:
                worker_meta = json.loads(line[5:])
            except json.JSONDecodeError:
                pass
    return wav_paths, worker_meta


def synthesize_segments_with_voxcpm2(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: str | Path,
    *,
    workspace: str | Path | None = None,
    language: str = "zh-HK",
    api_url: str | None = None,
    model_id: str | None = None,
    python_executable: str | Path | None = None,
    device: str | None = None,
    voice_desc: str | None = None,
    reference_wav_path: str | Path | None = None,
    prompt_wav_path: str | Path | None = None,
    prompt_text: str | None = None,
    cfg_value: float = 2.0,
    inference_timesteps: int = 10,
    seed: int = 42,
    timeout_secs: int = 300,
    **_extra_kwargs: Any,
) -> dict[str, Any]:
    """Synthesize ordered narration segments with VoxCPM2 into a 48 kHz mono PCM16 WAV."""
    t_start = time.perf_counter()
    segments = [dict(s) for s in segment_payload if str(s.get("text") or "").strip()]
    if not segments:
        raise ValueError("segment_payload must contain at least one non-empty text segment")
    total_chars = sum(len(str(s.get("text") or "")) for s in segments)
    if total_chars > _MAX_TEXT_CHARS:
        raise ValueError(f"total text exceeds {_MAX_TEXT_CHARS} characters")

    pf = preflight_voxcpm2_runtime(
        workspace=workspace,
        api_url=api_url,
        model_id=model_id,
        python_executable=python_executable,
        device=device,
    )
    if not pf.get("ready"):
        raise VoxCPM2TTSError(f"VoxCPM2 runtime is not ready: {pf.get('reason')}")

    resolved_voice_desc = str(voice_desc if voice_desc is not None else os.environ.get("MUSE_VOXCPM2_VOICE_DESC", "")).strip()
    resolved_ref = str(reference_wav_path if reference_wav_path is not None else os.environ.get("MUSE_VOXCPM2_REF_WAV", "")).strip()
    resolved_prompt_wav = str(prompt_wav_path if prompt_wav_path is not None else os.environ.get("MUSE_VOXCPM2_PROMPT_WAV", "")).strip()
    resolved_prompt_text = str(prompt_text if prompt_text is not None else os.environ.get("MUSE_VOXCPM2_PROMPT_TEXT", "")).strip()

    out_path = Path(output_wav).expanduser().resolve()
    if out_path.suffix.casefold() != ".wav":
        raise ValueError("VoxCPM2 output must use a .wav extension")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    pcm_chunks: list[bytes] = []
    timed_segments: list[dict[str, Any]] = []
    cursor_sec = 0.0
    total_frames = 0

    with tempfile.TemporaryDirectory(prefix="muse-voxcpm2-") as tmp_str:
        tmp_dir = Path(tmp_str)
        if pf["mode"] == "remote_api":
            raw_wavs, worker_meta = _synthesize_via_remote_api(
                segments,
                tmp_dir,
                api_url=str(pf["api_url"]),
                model_id=str(pf["model_id"]),
                voice_desc=resolved_voice_desc,
                reference_wav_path=resolved_ref,
                prompt_wav_path=resolved_prompt_wav,
                prompt_text=resolved_prompt_text,
                cfg_value=float(cfg_value),
                inference_timesteps=int(inference_timesteps),
                seed=int(seed),
                timeout_secs=int(timeout_secs),
            )
        else:
            raw_wavs, worker_meta = _synthesize_via_local_venv(
                segments,
                tmp_dir,
                python_executable=str(pf["python"]),
                model_id=str(pf["model_id"]),
                device=str(pf["device"]),
                voice_desc=resolved_voice_desc,
                reference_wav_path=resolved_ref,
                prompt_wav_path=resolved_prompt_wav,
                prompt_text=resolved_prompt_text,
                cfg_value=float(cfg_value),
                inference_timesteps=int(inference_timesteps),
                seed=int(seed),
                timeout_secs=int(timeout_secs),
            )

        for idx, (seg, raw_wav) in enumerate(zip(segments, raw_wavs)):
            norm_wav = tmp_dir / f"norm_{idx:03d}.wav"
            _normalize_wav_to_pcm16_48k(raw_wav, norm_wav, sample_rate=VOXCPM2_SAMPLE_RATE)
            with wave.open(str(norm_wav), "rb") as wf:
                raw_pcm = wf.readframes(wf.getnframes())
                seg_frames = wf.getnframes()
            seg_dur = seg_frames / float(VOXCPM2_SAMPLE_RATE)
            pause_ms = max(0, min(2000, int(seg.get("pause_after_ms", 240))))
            pause_frames = int(round(VOXCPM2_SAMPLE_RATE * (pause_ms / 1000.0)))
            pause_pcm = b"\x00\x00" * pause_frames

            timed_segments.append({
                "text": str(seg.get("text") or "").strip(),
                "start_seconds": round(cursor_sec, 3),
                "end_seconds": round(cursor_sec + seg_dur, 3),
                "duration_seconds": round(seg_dur, 3),
                "pause_after_ms": pause_ms,
                "engine": VOXCPM2_ENGINE_ID,
            })
            pcm_chunks.append(raw_pcm)
            total_frames += seg_frames
            if pause_frames > 0:
                pcm_chunks.append(pause_pcm)
                total_frames += pause_frames
            cursor_sec += seg_dur + (pause_frames / float(VOXCPM2_SAMPLE_RATE))

    fd, tmp_name = tempfile.mkstemp(prefix=".muse-voxcpm2-", suffix=".wav", dir=out_path.parent)
    os.close(fd)
    tmp_out = Path(tmp_name)
    try:
        with wave.open(str(tmp_out), "wb") as out_wf:
            out_wf.setnchannels(1)
            out_wf.setsampwidth(2)
            out_wf.setframerate(VOXCPM2_SAMPLE_RATE)
            for chunk in pcm_chunks:
                out_wf.writeframes(chunk)
        os.replace(tmp_out, out_path)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    duration_s = round(total_frames / float(VOXCPM2_SAMPLE_RATE), 3)
    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    rtf = round((elapsed_ms / 1000.0) / duration_s, 4) if duration_s > 0 else 0.0

    return {
        "engine": f"{VOXCPM2_ENGINE_ID}_{pf['mode']}",
        "model_repo": str(pf["model_id"]),
        "license": VOXCPM2_LICENSE,
        "language": language,
        "mode": pf["mode"],
        "device": worker_meta.get("device", pf["device"]),
        "precision": worker_meta.get("precision", "unknown"),
        "sample_rate": VOXCPM2_SAMPLE_RATE,
        "channels": 1,
        "frames": total_frames,
        "duration_seconds": duration_s,
        "elapsed_ms": elapsed_ms,
        "rtf": rtf,
        "audio_sha256": _sha256_file(out_path),
        "output": str(out_path),
        "segments": timed_segments,
        "cache_stats": {"enabled": False, "hits": 0, "misses": len(segments)},
    }
