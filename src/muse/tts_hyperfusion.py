"""Fail-closed contracts shared by Muse's optional local TTS adapters.

This module intentionally uses only the Python standard library. Heavy ML runtimes
remain in their own pinned environments and are invoked through child processes.
"""
from __future__ import annotations

import hashlib
import importlib.util
import math
import platform as platform_module
import re
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

INDEX_CODE_REPOSITORY = "https://github.com/solar2ain/mlx-indextts"
INDEX_CODE_REVISION = "1026564f418e633e885df349e42ccf31a0ea9884"
INDEX_MODEL_REPOSITORY = "https://huggingface.co/mlx-community/IndexTTS-2-fp16"
INDEX_MODEL_REVISION = "9208353496b58eedc40f31e22296acefd80111ce"
INDEX_WEIGHTS_LICENSE = "index-model-license"
INDEX_CODE_LICENSE = "MIT"

SOULX_CODE_REPOSITORY = "https://github.com/Soul-AILab/SoulX-Podcast"
SOULX_CODE_REVISION = "5ac9c0e1cfe596396200c7d38e3fd53b7b3fbf4b"
SOULX_MODEL_REPOSITORY = "https://huggingface.co/Soul-AILab/SoulX-Podcast-1.7B"
SOULX_MODEL_REVISION = "7d381e3aa4f2ac9e23201b57957fd0499f8f2fd1"
SOULX_DIALECT_MODEL_REPOSITORY = "https://huggingface.co/Soul-AILab/SoulX-Podcast-1.7B-dialect"
SOULX_DIALECT_MODEL_REVISION = "34057a258f54e06250eaec7ed3fb74c065a9d81b"
SOULX_LICENSE = "Apache-2.0"

INDEX_EMOTIONS = (
    "happy", "sad", "angry", "afraid", "disgusted",
    "melancholic", "surprised", "calm",
)
SOULX_DIALECTS = {
    "zh-cn": "",
    "en": "",
    "yue": "<|Yue|>",
    "sichuan": "<|Sichuan|>",
    "henan": "<|Henan|>",
}
SOULX_PARALINGUISTIC_TAGS = frozenset({
    "<|laughter|>", "<|sigh|>", "<|breathing|>",
    "<|coughing|>", "<|throat_clearing|>",
})
SOULX_DIALECT_TAGS = frozenset({"<|Yue|>", "<|Sichuan|>", "<|Henan|>"})

# Values read from this host's FFmpeg 8.1.1 help output for the afftdn filter.
# These are upstream filter defaults, not empirically calibrated denoising settings.
AFFTDN_DEFAULTS: dict[str, Any] = {
    "nr": 12.0, "nf": -50.0, "nt": "white", "rf": -38.0,
    "tn": 0, "tr": 0, "om": "output", "ad": 0.5, "fo": 1.0,
    "nl": "min", "bm": 1.25, "sn": "none", "gs": 0,
    "calibration_status": "uncalibrated",
}

_INDEX_REQUIRED_DEPENDENCIES = frozenset({
    "mlx", "numpy", "torch", "torchaudio", "transformers",
    "safetensors", "omegaconf", "librosa", "soundfile",
})
_SOULX_REQUIRED_DEPENDENCIES = frozenset({
    "torch", "torchaudio", "triton", "transformers",
    "s3tokenizer", "librosa", "diffusers", "accelerate",
})


class TTSHyperfusionError(RuntimeError):
    """A TTS adapter could not safely satisfy its pinned runtime contract."""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _expected_revisions(engine_id: str, model_variant: str = "base") -> tuple[str, str]:
    if engine_id == "index_mlx":
        return INDEX_CODE_REVISION, INDEX_MODEL_REVISION
    if engine_id == "soulx_podcast":
        model = SOULX_DIALECT_MODEL_REVISION if model_variant == "dialect" else SOULX_MODEL_REVISION
        return SOULX_CODE_REVISION, model
    raise ValueError(f"unknown TTS engine: {engine_id}")

def probe_tts_engine(
    engine_id: str,
    *,
    model_variant: str = "base",
    platform: str | None = None,
    machine: str | None = None,
    dependencies: Sequence[str] | set[str] | frozenset[str] | None = None,
    code_revision: str | None = None,
    model_revision: str | None = None,
    license_path: str | Path | None = None,
    cuda_available: bool | None = None,
) -> dict[str, Any]:
    """Pure-environment capability probe; it never imports an ML framework."""
    expected_code, expected_model = _expected_revisions(engine_id, model_variant)
    current_platform = platform or platform_module.system()
    current_machine = (machine or platform_module.machine()).casefold()
    reasons: list[str] = []
    if engine_id == "index_mlx":
        if current_platform != "Darwin" or current_machine not in {"arm64", "aarch64"}:
            reasons.append("unsupported: IndexTTS MLX requires macOS on Apple Silicon (arm64)")
        required = _INDEX_REQUIRED_DEPENDENCIES
        expected_license_marker = "index-model-license"
    else:
        if current_platform != "Linux":
            reasons.append("unsupported: pinned SoulX-Podcast inference path is Linux-only")
        if cuda_available is not True:
            reasons.append("unsupported: pinned SoulX-Podcast source requires CUDA; CPU/AMD/MPS paths are absent")
        required = _SOULX_REQUIRED_DEPENDENCIES
        expected_license_marker = "apache license"

    present = set(dependencies or ())
    missing = sorted(required - present)
    if missing:
        reasons.append("missing dependencies: " + ", ".join(missing))
    if code_revision != expected_code:
        reasons.append("code revision mismatch: expected " + expected_code)
    if model_revision != expected_model:
        reasons.append("model revision mismatch: expected " + expected_model)
    license_file = Path(license_path) if license_path is not None else None
    if license_file is None or not license_file.is_file() or license_file.is_symlink():
        reasons.append("required LICENSE/evidence file is missing or unsafe")
    else:
        try:
            license_text = license_file.read_text(encoding="utf-8", errors="strict").casefold()
        except (OSError, UnicodeError):
            license_text = ""
        if expected_license_marker not in license_text:
            reasons.append("LICENSE/evidence content does not identify " + expected_license_marker)

    unsupported = any(reason.startswith("unsupported:") for reason in reasons)
    status = "unsupported" if unsupported else ("blocked" if reasons else "ready")
    return {
        "engine": engine_id,
        "status": status,
        "platform": current_platform,
        "machine": current_machine,
        "expected_code_revision": expected_code,
        "observed_code_revision": code_revision,
        "expected_model_revision": expected_model,
        "observed_model_revision": model_revision,
        "required_dependencies": sorted(required),
        "missing_dependencies": missing,
        "license_path": str(license_file) if license_file else None,
        "reasons": reasons,
    }


def discover_dependencies(engine_id: str) -> set[str]:
    """Probe Python module presence without importing heavyweight libraries."""
    required = _INDEX_REQUIRED_DEPENDENCIES if engine_id == "index_mlx" else _SOULX_REQUIRED_DEPENDENCIES
    module_names = {
        "mlx": "mlx", "numpy": "numpy", "torch": "torch", "torchaudio": "torchaudio",
        "transformers": "transformers", "safetensors": "safetensors", "omegaconf": "omegaconf",
        "librosa": "librosa", "soundfile": "soundfile", "triton": "triton",
        "s3tokenizer": "s3tokenizer", "diffusers": "diffusers", "accelerate": "accelerate",
    }
    return {name for name in required if importlib.util.find_spec(module_names[name]) is not None}


def validate_index_parameters(parameters: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate explicit v2 controls while preserving None (unset) versus numeric zero."""
    values = dict(parameters or {})
    allowed = {"emotion", "emo_alpha", "diffusion_steps", "cfg_rate", "quantize", "seed", "max_text_tokens"}
    unknown = sorted(set(values) - allowed)
    if unknown:
        raise ValueError("unsupported IndexTTS parameters: " + ", ".join(unknown))

    alpha = values.get("emo_alpha")
    if alpha is not None and (
        isinstance(alpha, bool) or not isinstance(alpha, (int, float))
        or not math.isfinite(float(alpha)) or not 0.0 <= float(alpha) <= 1.0
    ):
        raise ValueError("emo_alpha must be unset or between 0 and 1")
    steps = values.get("diffusion_steps")
    if steps is not None and (isinstance(steps, bool) or not isinstance(steps, int) or steps <= 0 or steps > 200):
        raise ValueError("diffusion_steps must be unset or an integer in 1..200")
    cfg = values.get("cfg_rate")
    if cfg is not None and (
        isinstance(cfg, bool) or not isinstance(cfg, (int, float))
        or not math.isfinite(float(cfg)) or not 0.0 <= float(cfg) <= 1.0
    ):
        raise ValueError("cfg_rate must be unset or between 0 and 1")
    quantize = values.get("quantize")
    if quantize not in (None, 4, 8, "4", "8", "fp32"):
        raise ValueError("quantize must be unset, 4, 8 or fp32; fp16 is not a CLI option")
    seed = values.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1):
        raise ValueError("seed must be unset or an unsigned 32-bit integer")
    max_tokens = values.get("max_text_tokens")
    if max_tokens is not None and (isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 1815):
        raise ValueError("max_text_tokens must be unset or an integer in 1..1815")

    emotion = values.get("emotion")
    if emotion is not None:
        if not isinstance(emotion, str) or not emotion.strip():
            raise ValueError("emotion must be a supported emotion or weighted mixture")
        parts = [part.strip() for part in emotion.split(",")]
        weights: list[float] = []
        for part in parts:
            name, sep, raw_weight = part.partition(":")
            if name not in INDEX_EMOTIONS:
                raise ValueError("unsupported IndexTTS emotion: " + name)
            if sep:
                try:
                    weight = float(raw_weight)
                except ValueError as exc:
                    raise ValueError("emotion mixture weights must be finite numbers") from exc
                if not math.isfinite(weight) or weight < 0 or weight > 1:
                    raise ValueError("emotion mixture weights must be in 0..1")
                weights.append(weight)
            else:
                if len(parts) != 1:
                    raise ValueError("all mixed emotion entries must specify weights")
        if len(parts) > 1 and (len(weights) != len(parts) or sum(weights) > 1.000001):
            raise ValueError("emotion mixture weights must be present and sum to at most 1")
        if len({part.partition(":")[0] for part in parts}) != len(parts):
            raise ValueError("emotion names must not be repeated")
        values["emotion"] = ",".join(parts)

    return {
        "emotion": values.get("emotion"),
        "emo_alpha": float(alpha) if alpha is not None else None,
        "diffusion_steps": steps,
        "cfg_rate": float(cfg) if cfg is not None else None,
        "quantize": str(quantize) if quantize is not None else None,
        "seed": seed,
        "max_text_tokens": max_tokens,
    }


def validate_reference_audio_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Require caller-declared source and authorization, then verify file identity."""
    if not isinstance(record, Mapping):
        raise ValueError("reference audio source record is required")
    required = ("path", "sha256", "source_description", "authorization_status")
    if any(not isinstance(record.get(key), str) or not record[key].strip() for key in required):
        raise ValueError("reference audio requires path, SHA-256, source description and declared authorization")
    if record["authorization_status"] != "authorized":
        raise PermissionError("reference audio authorization was not declared authorized by the user")
    expected = record["sha256"].casefold()
    if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        raise ValueError("reference audio SHA-256 must be 64 lowercase hexadecimal characters")
    path = Path(record["path"]).expanduser()
    if path.is_symlink() or not path.is_file() or any(parent.is_symlink() for parent in path.parents):
        raise ValueError("reference audio path must be a regular file without symlink parents")
    path = path.resolve(strict=True)
    observed = sha256_file(path)
    if observed != expected:
        raise ValueError("reference audio SHA-256 does not match the current file")
    return {
        "path": str(path),
        "sha256": observed,
        "source_description": record["source_description"].strip(),
        "authorization_status": record["authorization_status"],
        "authorization_is_self_declared": True,
    }


def validate_soulx_dialogue(script: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the upstream {speakers:{}, text:[[speaker,text],...]} long-form form."""
    if not isinstance(script, Mapping) or set(script) != {"speakers", "text"}:
        raise ValueError("SoulX script must contain exactly speakers and text")
    speakers = script.get("speakers")
    turns = script.get("text")
    if not isinstance(speakers, Mapping) or not 1 <= len(speakers) <= 4:
        raise ValueError("SoulX requires between 1 and 4 speakers")
    normalized_speakers: dict[str, dict[str, str]] = {}
    for speaker_id, data in speakers.items():
        if speaker_id not in {"S1", "S2", "S3", "S4"} or not isinstance(data, Mapping):
            raise ValueError("SoulX speaker keys must be S1..S4 with object metadata")
        prompt_audio = data.get("prompt_audio")
        prompt_text = data.get("prompt_text")
        dialect_prompt = data.get("dialect_prompt", "")
        if not all(isinstance(value, str) and value.strip() for value in (prompt_audio, prompt_text)):
            raise ValueError(f"{speaker_id} needs prompt_audio and prompt_text")
        if not isinstance(dialect_prompt, str):
            raise ValueError(f"{speaker_id} dialect_prompt must be text")
        for token in re.findall(r"<\|[^|]+\|>", prompt_text + " " + dialect_prompt):
            if token not in SOULX_DIALECT_TAGS and token not in SOULX_PARALINGUISTIC_TAGS:
                raise ValueError("SoulX prompt contains a tag outside the allowlist: " + token)
        normalized_speakers[speaker_id] = {
            "prompt_audio": prompt_audio,
            "prompt_text": prompt_text,
            "dialect_prompt": dialect_prompt,
        }
    if not isinstance(turns, list) or not turns:
        raise ValueError("SoulX dialogue must contain at least one turn")
    normalized_turns: list[list[str]] = []
    for turn in turns:
        if not isinstance(turn, (list, tuple)) or len(turn) != 2:
            raise ValueError("each SoulX dialogue turn must be [speaker_id, text]")
        speaker_id, text = turn
        if speaker_id not in normalized_speakers or not isinstance(text, str) or not text.strip():
            raise ValueError("dialogue turn refers to an unknown speaker or empty text")
        for token in re.findall(r"<\|[^|]+\|>", text):
            if token not in SOULX_DIALECT_TAGS and token not in SOULX_PARALINGUISTIC_TAGS:
                raise ValueError("SoulX dialogue contains a tag outside the allowlist: " + token)
        normalized_turns.append([speaker_id, text])
    return {"speakers": normalized_speakers, "text": normalized_turns}


def validate_output_file(path: str | Path, *, max_bytes: int = 256 * 1024 * 1024) -> dict[str, Any]:
    output = Path(path)
    if output.is_symlink() or not output.is_file() or any(parent.is_symlink() for parent in output.parents):
        raise ValueError("TTS output must be a regular file without symlink parents")
    size = output.stat().st_size
    if size < 44 or size > max_bytes:
        raise ValueError("TTS output is empty or exceeds the configured byte limit")
    try:
        with wave.open(str(output), "rb") as stream:
            frames = stream.getnframes()
            rate = stream.getframerate()
            channels = stream.getnchannels()
            width = stream.getsampwidth()
    except (wave.Error, EOFError) as exc:
        raise ValueError("TTS output is not a valid WAV file") from exc
    if frames <= 0 or rate <= 0 or channels not in (1, 2) or width not in (1, 2, 3, 4):
        raise ValueError("TTS WAV stream metadata is invalid")
    return {
        "path": str(output.resolve()),
        "bytes": size,
        "sha256": sha256_file(output),
        "frames": frames,
        "sample_rate": rate,
        "channels": channels,
        "duration_seconds": round(frames / rate, 6),
    }


def _format_afftdn_value(name: str, value: Any) -> str:
    enum_values = {"nt": {"white", "vinyl", "shellac", "custom"},
                   "om": {"input", "output", "noise"}, "nl": {"none", "min", "max", "average"},
                   "sn": {"none", "start", "stop"}}
    if name in enum_values:
        if value not in enum_values[name]:
            raise ValueError(f"invalid afftdn value for {name}")
        return str(value)
    if name in {"tn", "tr", "gs"}:
        if isinstance(value, bool):
            return "1" if value else "0"
        if isinstance(value, int) and value in (0, 1):
            return str(value)
        raise ValueError(f"invalid afftdn boolean/integer value for {name}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"invalid afftdn numeric value for {name}")
    return format(float(value), ".8g")


def build_afftdn_filter(parameters: Mapping[str, Any] | None = None) -> str:
    values = dict(parameters or {})
    values.pop("calibration_status", None)
    unknown = sorted(set(values) - set(AFFTDN_DEFAULTS))
    if unknown:
        raise ValueError("unsupported afftdn options: " + ", ".join(unknown))
    merged = {key: AFFTDN_DEFAULTS[key] for key in (
        "nr", "nf", "nt", "rf", "tn", "tr", "om", "ad", "fo", "nl", "bm", "sn", "gs"
    )}
    merged.update(values)
    return ":".join(f"{name}={_format_afftdn_value(name, value)}" for name, value in merged.items())


def build_afftdn_command(
    ffmpeg_path: str | Path, input_path: str | Path, output_path: str | Path,
    parameters: Mapping[str, Any] | None = None,
) -> list[str]:
    source, output = Path(input_path), Path(output_path)
    if not source.is_file() or source.is_symlink():
        raise ValueError("afftdn input must be an existing regular audio file")
    if output.exists() or output.is_symlink():
        raise ValueError("afftdn output must not already exist")
    if not output.parent.is_dir() or output.parent.is_symlink():
        raise ValueError("afftdn output parent must be an existing regular directory")
    filter_value = build_afftdn_filter(parameters)
    return [
        str(ffmpeg_path), "-hide_banner", "-nostdin", "-n", "-i", str(source),
        "-af", filter_value, "-c:a", "pcm_s16le", str(output),
    ]


def run_bounded_process(
    argv: Sequence[str],
    *,
    timeout_seconds: float,
    max_log_bytes: int = 256 * 1024,
    cwd: str | Path | None = None,
    cancelled: Callable[[], bool] | None = None,
    popen_factory: Callable[..., Any] = subprocess.Popen,
) -> dict[str, Any]:
    """Run literal argv in a child, with timeout/cancel and bounded captured logs."""
    if not isinstance(argv, Sequence) or isinstance(argv, (str, bytes)) or not argv:
        raise ValueError("child process argv must be a non-empty sequence")
    if any(not isinstance(item, str) or not item for item in argv):
        raise ValueError("child process argv entries must be non-empty strings")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    process = popen_factory(
        list(argv), cwd=str(cwd) if cwd is not None else None,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        shell=False,
    )
    deadline = time.monotonic() + float(timeout_seconds)
    while True:
        if cancelled is not None and cancelled():
            process.terminate()
            try:
                process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
            raise TTSHyperfusionError("TTS child process cancelled")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            process.kill()
            process.communicate()
            raise TimeoutError("TTS child process timed out")
        try:
            stdout, stderr = process.communicate(timeout=min(0.1, remaining))
            break
        except subprocess.TimeoutExpired:
            continue
    stdout_bytes = stdout if isinstance(stdout, bytes) else str(stdout).encode("utf-8", "replace")
    stderr_bytes = stderr if isinstance(stderr, bytes) else str(stderr).encode("utf-8", "replace")
    if len(stdout_bytes) + len(stderr_bytes) > max_log_bytes:
        raise TTSHyperfusionError("TTS child process exceeded the bounded log-output limit")
    return {
        "returncode": process.returncode,
        "stdout": stdout_bytes.decode("utf-8", "replace"),
        "stderr": stderr_bytes.decode("utf-8", "replace"),
    }


def check_tts_publication_eligibility(narration_synthesis: Mapping[str, Any]) -> dict[str, Any]:
    """Check model-weight licensing; never infer that a self-supplied document is genuine."""
    if not isinstance(narration_synthesis, Mapping):
        return {"publish_eligible": False, "blockers": ["TTS license metadata is missing"]}
    license_name = narration_synthesis.get("license")
    if license_name == INDEX_WEIGHTS_LICENSE or narration_synthesis.get("non_commercial") is True:
        record = narration_synthesis.get("written_authorization")
        blockers: list[str] = []
        if not isinstance(record, Mapping):
            blockers.append("written Bilibili commercial authorization is required")
        else:
            path = record.get("path")
            expected = record.get("sha256")
            revision = narration_synthesis.get("model_revision")
            if record.get("issuer") != "Bilibili" or record.get("scope") != "commercial_use":
                blockers.append("written authorization must be from Bilibili and cover commercial use")
            if record.get("model_revision") != revision:
                blockers.append("written authorization model revision does not match the used weights")
            if not isinstance(path, str) or not Path(path).is_file() or Path(path).is_symlink():
                blockers.append("written authorization evidence file is missing or unsafe")
            elif not isinstance(expected, str) or re.fullmatch(r"[0-9a-f]{64}", expected) is None or sha256_file(path) != expected:
                blockers.append("written authorization evidence SHA-256 does not match")
        return {"publish_eligible": not blockers, "blockers": blockers}
    if license_name == SOULX_LICENSE:
        return {"publish_eligible": True, "blockers": []}
    return {"publish_eligible": False, "blockers": ["unknown or missing TTS model-weight license; publication fails closed"]}


def build_tts_manifest(
    *,
    engine: str,
    model_repo: str,
    model_revision: str,
    license_name: str,
    parameters: Mapping[str, Any],
    seed: int | None,
    output_path: str | Path,
    reference_audio_sources: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(engine, str) or not engine or not isinstance(model_revision, str):
        raise ValueError("TTS manifest requires engine and fixed model revision")
    if not reference_audio_sources:
        raise ValueError("TTS manifest requires reference audio source records")
    output = validate_output_file(output_path)
    refs = [dict(item) for item in reference_audio_sources]
    if any(item.get("authorization_status") != "authorized" or not item.get("sha256") for item in refs):
        raise ValueError("TTS manifest reference audio provenance is incomplete")
    manifest: dict[str, Any] = {
        "status": "completed", "engine": engine, "model_repo": model_repo,
        "model_revision": model_revision, "license": license_name,
        "non_commercial": license_name == INDEX_WEIGHTS_LICENSE,
        "parameters": dict(parameters), "seed": seed,
        "reference_audio_sources": refs,
        "output": output, "audio_sha256": output["sha256"],
        "created_by": "Muse TTS hyperfusion adapter",
    }
    if extra:
        manifest.update(dict(extra))
    return manifest


def run_tts_under_gpu_lease(
    workspace: str | Path,
    *,
    engine: str,
    operation: Callable[[], dict[str, Any]],
    wait_timeout_seconds: int = 90,
) -> dict[str, Any]:
    """Run one TTS operation under Muse's existing exclusive GPU resource lease.

    This is resource arbitration only; it creates no queue and does not bypass
    Commander authorization or scheduling.
    """
    root = Path(workspace).expanduser().resolve()
    if not root.is_dir() or root.is_symlink():
        raise TTSHyperfusionError("TTS requires an existing Muse workspace for GPU resource arbitration")
    database = root / "data" / "gpu-resources.sqlite3"
    if database.is_symlink() or any(parent.is_symlink() for parent in (database, *database.parents)):
        raise TTSHyperfusionError("GPU resource database path contains a symlink")
    try:
        from muse.gpu_resources import GpuLeaseSession, GpuResourceBusy, GpuResourceCoordinator
        from muse.model_service import probe_configured_model_service
        coordinator = GpuResourceCoordinator(database)
        owner_id = "tts-" + engine + "-" + __import__("secrets").token_hex(8)
        with GpuLeaseSession(
            coordinator, owner_id,
            model_probe=lambda: probe_configured_model_service(str(root)),
            wait_timeout_seconds=min(180, max(1, int(wait_timeout_seconds))),
            owner_kind="model_inference",
        ) as lease:
            lease.assert_valid()
            result = operation()
            lease.assert_valid()
            if not isinstance(result, dict):
                raise TTSHyperfusionError("TTS operation returned invalid provenance metadata")
            result["gpu_resource_lease"] = {
                "owner_kind": "model_inference", "owner_id": owner_id,
                "coordination": dict(lease.coordination),
                "status": "released_after_operation",
                "database": str(database),
            }
            return result
    except GpuResourceBusy as exc:
        raise TTSHyperfusionError("Muse GPU resource lease blocked TTS: " + str(exc)) from exc
