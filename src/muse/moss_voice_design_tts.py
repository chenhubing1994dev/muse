"""OpenMOSS/MOSS-TTS (MOSS-VoiceGenerator) Voice Design TTS adapter for Muse.

Official references (https://github.com/OpenMOSS/MOSS-TTS):
- Voice Design model: `OpenMOSS-Team/MOSS-VoiceGenerator` (zero-shot voice timbre,
  emotion, and style creation directly from natural-language descriptions; no
  reference audio required; Chinese & English).
- Related family models:
  - `OpenMOSS-Team/MOSS-TTS-v1.5` (48 kHz stereo TTS)
  - `OpenMOSS-Team/MOSS-TTSD-v1.0` (long-form multi-speaker dialogue)
  - `OpenMOSS-Team/MOSS-SoundEffect-v2.0` (48 kHz bilingual SFX)

Optimized for RX 6750 GRE 12 GB (`gfx1031` / `HSA_OVERRIDE_GFX_VERSION=10.3.0`)
with single-worker batch inference, automatic `bfloat16 -> float16 -> float32`
fallback, VRAM cleanup, and full telemetry (`elapsed_ms`, `rtf`, `precision`).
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
from muse.voxcpm2_tts import DEFAULT_ROCM_ENV, build_rocm_worker_env

MOSS_VD_ENGINE_ID = "moss_voice_generator"
MOSS_VD_ALIASES = frozenset({"moss_vd2", "moss_voice_design", "moss_voice_generator", "moss"})
MOSS_VD_REPO = "https://github.com/OpenMOSS/MOSS-TTS"
MOSS_VD_MODEL_ID_DEFAULT = "OpenMOSS-Team/MOSS-VoiceGenerator"
MOSS_VD_LICENSE = "Apache-2.0"
MOSS_VD_SAMPLE_RATE = 48_000
_MAX_TEXT_CHARS = 12_000

DEFAULT_AUDIO_TEMPERATURE = 1.5
DEFAULT_AUDIO_TOP_P = 0.6
DEFAULT_AUDIO_TOP_K = 50
DEFAULT_AUDIO_REPETITION_PENALTY = 1.1


class MossVoiceDesignTTSError(RuntimeError):
    """MOSS-VoiceGenerator synthesis failed or produced an invalid WAV."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_api_url(api_url: str | None = None) -> str:
    raw = str(
        api_url
        or os.environ.get("MUSE_MOSS_VD2_API_URL")
        or os.environ.get("MUSE_MOSS_VD_API_URL")
        or ""
    ).strip()
    return raw.rstrip("/") if raw else ""


def _resolve_model_id(model_id: str | None = None) -> str:
    raw = str(
        model_id
        or os.environ.get("MUSE_MOSS_VD2_MODEL_ID")
        or os.environ.get("MUSE_MOSS_VD_MODEL_ID")
        or ""
    ).strip()
    return raw or MOSS_VD_MODEL_ID_DEFAULT


def _resolve_device(device: str | None = None) -> str:
    raw = str(device or os.environ.get("MUSE_MOSS_VD2_DEVICE") or "auto").strip().lower()
    return raw or "auto"


def _candidate_python_paths(
    workspace: str | Path | None = None,
    python_executable: str | Path | None = None,
) -> list[Path]:
    candidates: list[Path] = []
    if python_executable:
        candidates.append(Path(python_executable).expanduser())
    for env_name in ("MUSE_MOSS_VD2_PYTHON", "MUSE_MOSS_VD_PYTHON"):
        env_py = os.environ.get(env_name, "").strip()
        if env_py:
            candidates.append(Path(env_py).expanduser())
    if workspace is not None:
        ws = Path(workspace).expanduser()
        for rel in (
            (".venv-moss-vd", "bin", "python"),
            (".venv-moss-tts", "bin", "python"),
            (".venv-voxcpm2", "bin", "python"),
            (".venv-moss-vd", "Scripts", "python.exe"),
            (".venv-moss-tts", "Scripts", "python.exe"),
        ):
            candidates.append(ws.joinpath(*rel))
    home = Path.home()
    candidates.append(home / ".local" / "share" / "muse" / "moss-vd-venv" / "bin" / "python")
    candidates.append(home / ".venvs" / "moss-tts" / "bin" / "python")
    return candidates


def _probe_python_moss(python_path: Path) -> tuple[bool, str]:
    if not python_path.is_file():
        return False, f"python executable not found: {python_path}"
    probe_code = (
        "import sys; "
        "v = sys.version_info[:2]; "
        "assert (3, 10) <= v < (3, 13), f'unsupported python {v[0]}.{v[1]} (need 3.10..3.12)'; "
        "import torch, transformers; "
        "print('OK', f'{v[0]}.{v[1]}', transformers.__version__)"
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


def preflight_moss_vd_runtime(
    workspace: str | Path | None = None,
    *,
    api_url: str | None = None,
    model_id: str | None = None,
    python_executable: str | Path | None = None,
    device: str | None = None,
) -> dict[str, Any]:
    """Check whether OpenMOSS MOSS-VoiceGenerator is usable via remote API or isolated venv."""
    resolved_api = _resolve_api_url(api_url)
    resolved_model = _resolve_model_id(model_id)
    resolved_device = _resolve_device(device)

    if resolved_api:
        return {
            "ready": True,
            "status": "ready",
            "mode": "remote_api",
            "repo": MOSS_VD_REPO,
            "api_url": resolved_api,
            "model_id": resolved_model,
            "device": "remote",
            "python": None,
            "reason": "remote MOSS-VoiceGenerator API URL configured",
        }

    last_reason = (
        "no MOSS-VoiceGenerator Python venv found "
        "(set MUSE_MOSS_VD2_PYTHON or MUSE_MOSS_VD2_API_URL)"
    )
    for cand in _candidate_python_paths(workspace=workspace, python_executable=python_executable):
        ok, detail = _probe_python_moss(cand)
        if ok:
            return {
                "ready": True,
                "status": "ready",
                "mode": "local_venv",
                "repo": MOSS_VD_REPO,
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
        "repo": MOSS_VD_REPO,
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
    sample_rate: int = MOSS_VD_SAMPLE_RATE,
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
        raise MossVoiceDesignTTSError(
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
    default_instruction: str,
    audio_temperature: float,
    audio_top_p: float,
    audio_top_k: int,
    audio_repetition_penalty: float,
    timeout_secs: int,
) -> tuple[list[Path], dict[str, Any]]:
    wav_paths: list[Path] = []
    endpoint = (
        api_url
        if api_url.endswith(("/synthesize", "/tts", "/v1/audio/speech", "/generate"))
        else f"{api_url}/tts"
    )
    for idx, seg in enumerate(segments):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        instruction = str(
            seg.get("voice_desc")
            or seg.get("style_prompt")
            or seg.get("persona_style_hint")
            or seg.get("tts_instruct")
            or default_instruction
            or ""
        ).strip()
        payload: dict[str, Any] = {
            "model": model_id,
            "text": text,
            "instruction": instruction,
            "audio_temperature": audio_temperature,
            "audio_top_p": audio_top_p,
            "audio_top_k": audio_top_k,
            "audio_repetition_penalty": audio_repetition_penalty,
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "audio/wav"},
            method="POST",
        )
        raw_out = tmp_dir / f"moss_vd_api_{idx:03d}.wav"
        try:
            with urllib.request.urlopen(req, timeout=timeout_secs) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            raise MossVoiceDesignTTSError(f"MOSS-VoiceGenerator API HTTP {exc.code}: {exc.reason}") from exc
        except Exception as exc:
            raise MossVoiceDesignTTSError(f"MOSS-VoiceGenerator API request failed: {type(exc).__name__}: {exc}") from exc
        if len(data) < 44 or data[:4] != b"RIFF":
            raise MossVoiceDesignTTSError("MOSS-VoiceGenerator API did not return a valid WAV payload")
        raw_out.write_bytes(data)
        wav_paths.append(raw_out)
    return wav_paths, {"precision": "remote", "device": "remote"}


_LOCAL_WORKER_SCRIPT = r"""
import gc, json, sys
from pathlib import Path
import torch
import torchaudio
from transformers import AutoModel, AutoProcessor

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
model_id = cfg["model_id"]
device = cfg["device"]
if not device or device == "auto":
    device = "cuda" if torch.cuda.is_available() else "cpu"

is_rocm = bool(getattr(torch.version, "hip", None))
candidate_dtypes = (
    ([torch.float16, torch.bfloat16, torch.float32] if is_rocm else [torch.bfloat16, torch.float16, torch.float32])
    if device.startswith("cuda")
    else [torch.float32]
)

processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
model = None
used_precision = "float32"
last_err = None
for dt in candidate_dtypes:
    try:
        model = AutoModel.from_pretrained(
            model_id,
            trust_remote_code=True,
            torch_dtype=dt,
        ).to(device).eval()
        used_precision = str(dt).replace("torch.", "")
        break
    except Exception as exc:
        last_err = exc
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

if model is None:
    raise RuntimeError(f"failed to load {model_id} on {device}: {last_err}")

try:
    for item in cfg["items"]:
        text = item["text"]
        instruction = item.get("instruction") or ""
        if hasattr(processor, "build_user_message"):
            conv = [processor.build_user_message(text=text, instruction=instruction)]
            prompt = processor.apply_chat_template(conv, tokenize=False, add_generation_prompt=True)
        else:
            prompt = f"{instruction}\n{text}" if instruction else text
        inputs = processor(prompt, return_tensors="pt").to(device)
        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                audio_temperature=float(cfg["audio_temperature"]),
                audio_top_p=float(cfg["audio_top_p"]),
                audio_top_k=int(cfg["audio_top_k"]),
                audio_repetition_penalty=float(cfg["audio_repetition_penalty"]),
            )
        if hasattr(processor, "decode"):
            decoded = processor.decode(outputs)
            audio = decoded[0]["audio"]["array"] if isinstance(decoded, list) else decoded["audio"]["array"]
            sr = int(decoded[0]["audio"].get("sampling_rate", 24000)) if isinstance(decoded, list) else 24000
        else:
            audio = outputs
            sr = 24000
        tensor = audio if torch.is_tensor(audio) else torch.tensor(audio, dtype=torch.float32)
        if tensor.ndim == 1:
            tensor = tensor.unsqueeze(0)
        torchaudio.save(item["out_path"], tensor.detach().cpu().float(), sr)
finally:
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

print("META=" + json.dumps({"precision": used_precision, "device": device, "rocm": is_rocm}))
"""


def _synthesize_via_local_venv(
    segments: list[dict[str, Any]],
    tmp_dir: Path,
    *,
    python_executable: str,
    model_id: str,
    device: str,
    default_instruction: str,
    audio_temperature: float,
    audio_top_p: float,
    audio_top_k: int,
    audio_repetition_penalty: float,
    timeout_secs: int,
) -> tuple[list[Path], dict[str, Any]]:
    items: list[dict[str, str]] = []
    wav_paths: list[Path] = []
    for idx, seg in enumerate(segments):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        instruction = str(
            seg.get("voice_desc")
            or seg.get("style_prompt")
            or seg.get("persona_style_hint")
            or seg.get("tts_instruct")
            or default_instruction
            or ""
        ).strip()
        out_p = tmp_dir / f"moss_vd_seg_{idx:03d}.wav"
        items.append({"text": text, "instruction": instruction, "out_path": str(out_p)})
        wav_paths.append(out_p)
    if not items:
        raise MossVoiceDesignTTSError("no non-empty segments to synthesize")

    cfg_path = tmp_dir / "moss_vd_job.json"
    cfg_path.write_text(
        json.dumps(
            {
                "model_id": model_id,
                "device": device,
                "audio_temperature": audio_temperature,
                "audio_top_p": audio_top_p,
                "audio_top_k": audio_top_k,
                "audio_repetition_penalty": audio_repetition_penalty,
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
        raise MossVoiceDesignTTSError(f"local MOSS-VoiceGenerator worker failed (exit={proc.returncode}): {err_tail}")
    for p in wav_paths:
        if not p.is_file() or p.stat().st_size < 44:
            raise MossVoiceDesignTTSError(f"local MOSS-VoiceGenerator worker did not produce valid WAV: {p.name}")

    worker_meta: dict[str, Any] = {"precision": "unknown", "device": device}
    for line in (proc.stdout or "").splitlines():
        if line.startswith("META="):
            try:
                worker_meta = json.loads(line[5:])
            except json.JSONDecodeError:
                pass
    return wav_paths, worker_meta


def synthesize_segments_with_moss_vd(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: str | Path,
    *,
    workspace: str | Path | None = None,
    language: str = "zh-CN",
    api_url: str | None = None,
    model_id: str | None = None,
    python_executable: str | Path | None = None,
    device: str | None = None,
    voice_desc: str | None = None,
    audio_temperature: float = DEFAULT_AUDIO_TEMPERATURE,
    audio_top_p: float = DEFAULT_AUDIO_TOP_P,
    audio_top_k: int = DEFAULT_AUDIO_TOP_K,
    audio_repetition_penalty: float = DEFAULT_AUDIO_REPETITION_PENALTY,
    timeout_secs: int = 300,
    **_extra_kwargs: Any,
) -> dict[str, Any]:
    """Synthesize ordered narration segments with MOSS-VoiceGenerator into a 48 kHz mono PCM16 WAV."""
    t_start = time.perf_counter()
    segments = [dict(s) for s in segment_payload if str(s.get("text") or "").strip()]
    if not segments:
        raise ValueError("segment_payload must contain at least one non-empty text segment")
    total_chars = sum(len(str(s.get("text") or "")) for s in segments)
    if total_chars > _MAX_TEXT_CHARS:
        raise ValueError(f"total text exceeds {_MAX_TEXT_CHARS} characters")

    pf = preflight_moss_vd_runtime(
        workspace=workspace,
        api_url=api_url,
        model_id=model_id,
        python_executable=python_executable,
        device=device,
    )
    if not pf.get("ready"):
        raise MossVoiceDesignTTSError(f"MOSS-VoiceGenerator runtime is not ready: {pf.get('reason')}")

    default_inst = str(
        voice_desc
        if voice_desc is not None
        else os.environ.get("MUSE_MOSS_VD2_VOICE_DESC", "")
    ).strip()

    out_path = Path(output_wav).expanduser().resolve()
    if out_path.suffix.casefold() != ".wav":
        raise ValueError("MOSS-VoiceGenerator output must use a .wav extension")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    pcm_chunks: list[bytes] = []
    timed_segments: list[dict[str, Any]] = []
    cursor_sec = 0.0
    total_frames = 0

    with tempfile.TemporaryDirectory(prefix="muse-moss-vd-") as tmp_str:
        tmp_dir = Path(tmp_str)
        if pf["mode"] == "remote_api":
            raw_wavs, worker_meta = _synthesize_via_remote_api(
                segments,
                tmp_dir,
                api_url=str(pf["api_url"]),
                model_id=str(pf["model_id"]),
                default_instruction=default_inst,
                audio_temperature=float(audio_temperature),
                audio_top_p=float(audio_top_p),
                audio_top_k=int(audio_top_k),
                audio_repetition_penalty=float(audio_repetition_penalty),
                timeout_secs=int(timeout_secs),
            )
        else:
            raw_wavs, worker_meta = _synthesize_via_local_venv(
                segments,
                tmp_dir,
                python_executable=str(pf["python"]),
                model_id=str(pf["model_id"]),
                device=str(pf["device"]),
                default_instruction=default_inst,
                audio_temperature=float(audio_temperature),
                audio_top_p=float(audio_top_p),
                audio_top_k=int(audio_top_k),
                audio_repetition_penalty=float(audio_repetition_penalty),
                timeout_secs=int(timeout_secs),
            )

        for idx, (seg, raw_wav) in enumerate(zip(segments, raw_wavs)):
            norm_wav = tmp_dir / f"norm_{idx:03d}.wav"
            _normalize_wav_to_pcm16_48k(raw_wav, norm_wav, sample_rate=MOSS_VD_SAMPLE_RATE)
            with wave.open(str(norm_wav), "rb") as wf:
                raw_pcm = wf.readframes(wf.getnframes())
                seg_frames = wf.getnframes()
            seg_dur = seg_frames / float(MOSS_VD_SAMPLE_RATE)
            pause_ms = max(0, min(2000, int(seg.get("pause_after_ms", 240))))
            pause_frames = int(round(MOSS_VD_SAMPLE_RATE * (pause_ms / 1000.0)))
            pause_pcm = b"\x00\x00" * pause_frames

            timed_segments.append({
                "text": str(seg.get("text") or "").strip(),
                "start_seconds": round(cursor_sec, 3),
                "end_seconds": round(cursor_sec + seg_dur, 3),
                "duration_seconds": round(seg_dur, 3),
                "pause_after_ms": pause_ms,
                "engine": MOSS_VD_ENGINE_ID,
            })
            pcm_chunks.append(raw_pcm)
            total_frames += seg_frames
            if pause_frames > 0:
                pcm_chunks.append(pause_pcm)
                total_frames += pause_frames
            cursor_sec += seg_dur + (pause_frames / float(MOSS_VD_SAMPLE_RATE))

    fd, tmp_name = tempfile.mkstemp(prefix=".muse-moss-vd-", suffix=".wav", dir=out_path.parent)
    os.close(fd)
    tmp_out = Path(tmp_name)
    try:
        with wave.open(str(tmp_out), "wb") as out_wf:
            out_wf.setnchannels(1)
            out_wf.setsampwidth(2)
            out_wf.setframerate(MOSS_VD_SAMPLE_RATE)
            for chunk in pcm_chunks:
                out_wf.writeframes(chunk)
        os.replace(tmp_out, out_path)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)

    duration_s = round(total_frames / float(MOSS_VD_SAMPLE_RATE), 3)
    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    rtf = round((elapsed_ms / 1000.0) / duration_s, 4) if duration_s > 0 else 0.0

    return {
        "engine": f"{MOSS_VD_ENGINE_ID}_{pf['mode']}",
        "model_repo": str(pf["model_id"]),
        "upstream_repo": MOSS_VD_REPO,
        "license": MOSS_VD_LICENSE,
        "language": language,
        "mode": pf["mode"],
        "device": worker_meta.get("device", pf["device"]),
        "precision": worker_meta.get("precision", "unknown"),
        "sample_rate": MOSS_VD_SAMPLE_RATE,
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
