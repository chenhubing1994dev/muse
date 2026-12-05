"""Optional IndexTTS-2 MLX CLI adapter; MLX is isolated from the Muse core."""
from __future__ import annotations

import hashlib
import json
import platform
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.tts_hyperfusion import (
    INDEX_CODE_REVISION,
    INDEX_CODE_REPOSITORY,
    INDEX_MODEL_REPOSITORY,
    INDEX_MODEL_REVISION,
    INDEX_WEIGHTS_LICENSE,
    TTSHyperfusionError,
    build_afftdn_command,
    build_tts_manifest,
    probe_tts_engine,
    run_bounded_process,
    run_tts_under_gpu_lease,
    sha256_file,
    validate_index_parameters,
    validate_output_file,
    validate_reference_audio_record,
)


def _read_marker(path: Path, expected: str, label: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise TTSHyperfusionError(f"{label} revision marker is missing")
    if path.read_text(encoding="utf-8").strip() != expected:
        raise TTSHyperfusionError(f"{label} revision marker mismatch: expected {expected}")


def _resolve_config(config: Mapping[str, Any]) -> dict[str, Any]:
    if platform.system() != "Darwin" or platform.machine().casefold() not in {"arm64", "aarch64"}:
        raise TTSHyperfusionError("unsupported: IndexTTS MLX requires macOS on Apple Silicon")
    required = ("code_dir", "model_dir", "python_executable", "license_path", "code_revision", "model_revision")
    if any(not isinstance(config.get(name), str) or not config[name].strip() for name in required):
        raise TTSHyperfusionError("IndexTTS config requires code/model dirs, Python, LICENSE and fixed revisions")
    code_dir = Path(config["code_dir"]).expanduser()
    model_dir = Path(config["model_dir"]).expanduser()
    python_executable = Path(config["python_executable"]).expanduser()
    license_path = Path(config["license_path"]).expanduser()
    for label, path in (("IndexTTS code", code_dir), ("IndexTTS model", model_dir)):
        if path.is_symlink() or not path.is_dir() or any(parent.is_symlink() for parent in path.parents):
            raise TTSHyperfusionError(f"{label} directory is missing or unsafe")
    if python_executable.is_symlink() or not python_executable.is_file():
        raise TTSHyperfusionError("IndexTTS isolated Python executable is missing or unsafe")
    if config["code_revision"] != INDEX_CODE_REVISION or config["model_revision"] != INDEX_MODEL_REVISION:
        raise TTSHyperfusionError("IndexTTS configured code/model revision does not match the pinned revision")
    _read_marker(code_dir / "MUSE_UPSTREAM_REVISION", INDEX_CODE_REVISION, "IndexTTS code")
    _read_marker(model_dir / "MUSE_MODEL_REVISION", INDEX_MODEL_REVISION, "IndexTTS model")
    if not (code_dir / "mlx_indextts" / "cli.py").is_file():
        raise TTSHyperfusionError("pinned IndexTTS CLI source is missing")
    missing_weights = [
        name for name in ("gpt.safetensors", "s2mel.safetensors", "bigvgan.safetensors")
        if not (model_dir / name).is_file()
    ]
    if missing_weights:
        raise TTSHyperfusionError("IndexTTS model weights are incomplete: " + ", ".join(missing_weights))
    return {
        **dict(config), "code_dir": code_dir.resolve(), "model_dir": model_dir.resolve(),
        "python_executable": python_executable.resolve(),
        "license_path": license_path.resolve() if license_path.exists() else license_path,
    }


def _probe_runtime(
    config: Mapping[str, Any],
    *,
    process_runner: Callable[..., dict[str, Any]] = run_bounded_process,
) -> dict[str, Any]:
    probe_code = (
        "import importlib.util,json\n"
        "mods=['mlx','numpy','torch','torchaudio','transformers','safetensors','omegaconf','librosa','soundfile']\n"
        "print(json.dumps({'dependencies':[m for m in mods if importlib.util.find_spec(m) is not None]}))\n"
    )
    result = process_runner(
        [str(config["python_executable"]), "-c", probe_code],
        timeout_seconds=30, max_log_bytes=32 * 1024, cwd=config["code_dir"],
    )
    if result["returncode"] != 0:
        raise TTSHyperfusionError("IndexTTS isolated Python dependency probe failed")
    try:
        dependencies = set(json.loads(result["stdout"].strip().splitlines()[-1]).get("dependencies", []))
    except (json.JSONDecodeError, IndexError) as exc:
        raise TTSHyperfusionError("IndexTTS isolated Python probe returned invalid JSON") from exc
    return probe_tts_engine(
        "index_mlx", platform=platform.system(), machine=platform.machine(),
        dependencies=dependencies, code_revision=config["code_revision"],
        model_revision=config["model_revision"], license_path=config["license_path"],
    )


def _validate_speaker_cache(path: Path, reference: Mapping[str, Any]) -> None:
    sidecar = path.with_suffix(path.suffix + ".json")
    if path.is_symlink() or not path.is_file() or sidecar.is_symlink() or not sidecar.is_file():
        raise TTSHyperfusionError("IndexTTS speaker .npz cache and provenance sidecar are required")
    try:
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TTSHyperfusionError("IndexTTS speaker cache provenance is invalid") from exc
    if (
        not isinstance(metadata, dict)
        or metadata.get("model_revision") != INDEX_MODEL_REVISION
        or metadata.get("reference_audio_sha256") != reference["sha256"]
        or metadata.get("speaker_file_sha256") != sha256_file(path)
    ):
        raise TTSHyperfusionError("IndexTTS speaker cache does not match current model/reference audio")


def _precompute_index_speaker_unleased(
    config: Mapping[str, Any],
    *,
    reference_audio: Mapping[str, Any],
    output_path: str | Path,
    timeout_seconds: int,
    max_output_bytes: int,
    cancelled: Callable[[], bool] | None,
    process_runner: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    resolved = _resolve_config(config)
    reference = validate_reference_audio_record(reference_audio)
    probe = _probe_runtime(resolved, process_runner=process_runner)
    if probe["status"] != "ready":
        raise TTSHyperfusionError("IndexTTS runtime " + probe["status"] + ": " + "; ".join(probe["reasons"]))
    output = Path(output_path)
    if output.exists() or output.is_symlink() or output.suffix.casefold() != ".npz":
        raise TTSHyperfusionError("speaker cache output must be a new .npz file")
    argv = [
        str(resolved["python_executable"]), "-m", "mlx_indextts.cli", "speaker",
        "--model", str(resolved["model_dir"]), "--ref-audio", reference["path"], "--output", str(output),
    ]
    result = process_runner(
        argv, timeout_seconds=timeout_seconds, max_log_bytes=128 * 1024,
        cwd=resolved["code_dir"], cancelled=cancelled,
    )
    if result["returncode"] != 0 or not output.is_file() or output.stat().st_size > max_output_bytes:
        raise TTSHyperfusionError("IndexTTS speaker pre-computation failed or exceeded output limit")
    metadata = {
        "engine": "index_mlx", "model_revision": INDEX_MODEL_REVISION,
        "reference_audio_sha256": reference["sha256"],
        "reference_audio_source": reference["source_description"],
        "reference_audio_authorization_status": reference["authorization_status"],
        "speaker_file_sha256": sha256_file(output),
    }
    output.with_suffix(output.suffix + ".json").write_text(
        json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8",
    )
    return metadata


def precompute_index_speaker(
    config: Mapping[str, Any],
    *,
    reference_audio: Mapping[str, Any],
    output_path: str | Path,
    timeout_seconds: int = 600,
    max_output_bytes: int = 32 * 1024 * 1024,
    cancelled: Callable[[], bool] | None = None,
    process_runner: Callable[..., dict[str, Any]] = run_bounded_process,
) -> dict[str, Any]:
    workspace = config.get("workspace")
    if not isinstance(workspace, str) or not workspace:
        raise TTSHyperfusionError("IndexTTS config must include the Muse workspace for GPU lease arbitration")
    return run_tts_under_gpu_lease(
        workspace, engine="index_mlx",
        operation=lambda: _precompute_index_speaker_unleased(
            config, reference_audio=reference_audio, output_path=output_path,
            timeout_seconds=timeout_seconds, max_output_bytes=max_output_bytes,
            cancelled=cancelled, process_runner=process_runner,
        ),
        wait_timeout_seconds=min(timeout_seconds, 180),
    )


def _build_generate_argv(
    config: Mapping[str, Any],
    *,
    reference_path: str,
    text: str,
    output_path: Path,
    parameters: Mapping[str, Any],
) -> list[str]:
    argv = [
        str(config["python_executable"]), "-m", "mlx_indextts.cli", "generate",
        "--model", str(config["model_dir"]), "--ref-audio", reference_path,
        "--text", text, "--output", str(output_path),
    ]
    cli_flags = {
        "max_text_tokens": "--max-text-tokens", "emotion": "--emotion",
        "emo_alpha": "--emo-alpha", "diffusion_steps": "--diffusion-steps",
        "cfg_rate": "--cfg-rate", "quantize": "--quantize", "seed": "--seed",
    }
    for key, flag in cli_flags.items():
        value = parameters.get(key)
        if value is not None:
            argv.extend([flag, str(value)])
    return argv


def _synthesize_index_mlx_unleased(
    text: str,
    output_path: str | Path,
    *,
    config: Mapping[str, Any],
    reference_audio: Mapping[str, Any],
    parameters: Mapping[str, Any] | None,
    segments: list[Mapping[str, Any]] | None,
    timeout_seconds: int,
    max_output_bytes: int,
    cancelled: Callable[[], bool] | None,
    process_runner: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    resolved = _resolve_config(config)
    reference = validate_reference_audio_record(reference_audio)
    runtime = _probe_runtime(resolved, process_runner=process_runner)
    if runtime["status"] != "ready":
        raise TTSHyperfusionError("IndexTTS runtime " + runtime["status"] + ": " + "; ".join(runtime["reasons"]))
    base_parameters = validate_index_parameters(parameters)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("IndexTTS text must not be empty")
    if segments is not None:
        if not isinstance(segments, list) or not 1 <= len(segments) <= 64:
            raise ValueError("IndexTTS segments must contain 1..64 entries")
        normalized_segments = []
        for item in segments:
            if not isinstance(item, Mapping) or not isinstance(item.get("text"), str) or not item["text"].strip():
                raise ValueError("each IndexTTS segment requires non-empty text")
            specific = dict(parameters or {})
            for key in ("emotion", "emo_alpha", "diffusion_steps", "cfg_rate", "quantize", "seed", "max_text_tokens"):
                if key in item:
                    specific[key] = item[key]
            normalized_segments.append((item["text"].strip(), validate_index_parameters(specific)))
        if "\n".join(item[0] for item in normalized_segments) != text.strip():
            raise ValueError("explicit segment text must exactly equal narration text joined by newline")
    else:
        normalized_segments = [(text.strip(), base_parameters)]

    output = Path(output_path)
    if output.exists() or output.is_symlink() or output.suffix.casefold() != ".wav":
        raise TTSHyperfusionError("IndexTTS output must be a new .wav path")
    if not output.parent.is_dir() or output.parent.is_symlink():
        raise TTSHyperfusionError("IndexTTS output directory must already exist")
    reference_path = reference["path"]
    speaker_npz = resolved.get("speaker_npz")
    if speaker_npz:
        speaker_path = Path(str(speaker_npz)).expanduser()
        _validate_speaker_cache(speaker_path, reference)
        reference_path = str(speaker_path.resolve())

    with tempfile.TemporaryDirectory(prefix=".muse-index-tts-", dir=str(output.parent)) as temp:
        temp_root = Path(temp)
        raw_files: list[Path] = []
        for index, (segment_text, segment_params) in enumerate(normalized_segments, start=1):
            segment_output = temp_root / f"segment-{index:03d}.wav"
            argv = _build_generate_argv(
                resolved, reference_path=reference_path, text=segment_text,
                output_path=segment_output, parameters=segment_params,
            )
            result = process_runner(
                argv, timeout_seconds=timeout_seconds, max_log_bytes=256 * 1024,
                cwd=resolved["code_dir"], cancelled=cancelled,
            )
            if result["returncode"] != 0:
                raise TTSHyperfusionError("IndexTTS generation failed: " + result.get("stderr", "")[-1000:])
            validate_output_file(segment_output, max_bytes=max_output_bytes)
            raw_files.append(segment_output)

        raw_combined = temp_root / "voiceover.raw.wav"
        ffmpeg = str(resolved.get("ffmpeg_path") or "ffmpeg")
        if len(raw_files) == 1:
            raw_combined.write_bytes(raw_files[0].read_bytes())
        else:
            concat_file = temp_root / "concat.txt"
            concat_file.write_text(
                "".join("file '" + path.resolve().as_posix().replace("'", "'\\''") + "'\n" for path in raw_files),
                encoding="utf-8",
            )
            concat_result = process_runner(
                [ffmpeg, "-hide_banner", "-nostdin", "-n", "-f", "concat", "-safe", "0",
                 "-i", str(concat_file), "-c:a", "pcm_s16le", str(raw_combined)],
                timeout_seconds=timeout_seconds, max_log_bytes=128 * 1024,
                cwd=temp_root, cancelled=cancelled,
            )
            if concat_result["returncode"] != 0:
                raise TTSHyperfusionError("IndexTTS segment concatenation failed")
        validate_output_file(raw_combined, max_bytes=max_output_bytes)
        raw_sha256 = sha256_file(raw_combined)
        denoise = resolved.get("afftdn", True)
        if denoise:
            denoise_result = process_runner(
                build_afftdn_command(ffmpeg, raw_combined, output, resolved.get("afftdn_parameters")),
                timeout_seconds=timeout_seconds, max_log_bytes=128 * 1024,
                cwd=temp_root, cancelled=cancelled,
            )
            if denoise_result["returncode"] != 0:
                raise TTSHyperfusionError("FFmpeg afftdn post-processing failed closed")
            denoise_fact = {
                "status": "completed", "filter": "afftdn",
                "parameters": dict(resolved.get("afftdn_parameters") or {}),
                "defaults": not bool(resolved.get("afftdn_parameters")),
                "calibration_status": "uncalibrated", "source_audio_sha256": raw_sha256,
            }
        else:
            output.write_bytes(raw_combined.read_bytes())
            denoise_fact = {"status": "not_requested", "calibration_status": "not_applicable"}
        output_fact = validate_output_file(output, max_bytes=max_output_bytes)

    manifest = build_tts_manifest(
        engine="index_mlx", model_repo=INDEX_MODEL_REPOSITORY,
        model_revision=INDEX_MODEL_REVISION, license_name=INDEX_WEIGHTS_LICENSE,
        parameters={
            "requested": dict(parameters or {}),
            "readme_defaults": {"emo_alpha": 0.6, "diffusion_steps": 25, "cfg_rate": 0.7,
                                "quantize": None, "max_text_tokens": 120},
            "tweet_claims": {"weight_precision_claim": "fp16", "diffusion_steps": 40,
                             "emo_alpha_range": [0.25, 0.30]},
            "model_card_weight_tensor_precision": "mixed_fp16_fp32",
            "fp16_cli_quantize_available": False,
            "effective_segments": [
                {"text_sha256": hashlib.sha256(item[0].encode("utf-8")).hexdigest(),
                 **{key: value for key, value in item[1].items() if value is not None}}
                for item in normalized_segments
            ],
        },
        seed=base_parameters.get("seed"), output_path=output,
        reference_audio_sources=[reference],
        extra={
            "code_repository": INDEX_CODE_REPOSITORY, "code_revision": INDEX_CODE_REVISION,
            "language": "zh-HK", "sample_rate": output_fact["sample_rate"],
            "segment_count": len(normalized_segments), "raw_audio_sha256": raw_sha256,
            "afftdn": denoise_fact, "backend_capabilities": [
                "emotion", "emotion_mixture", "emo_alpha", "long_text_token_splitting",
                "diffusion_steps", "cfg_rate", "speaker_npz_precompute",
            ],
            "unsupported_controls": ["phoneme_alignment", "guaranteed_two_long_segments"],
        },
    )
    manifest.update({
        "bytes": output_fact["bytes"], "duration_seconds": output_fact["duration_seconds"],
        "frames": output_fact["frames"], "channels": output_fact["channels"],
    })
    return manifest


def synthesize_index_mlx(
    text: str,
    output_path: str | Path,
    *,
    config: Mapping[str, Any],
    reference_audio: Mapping[str, Any],
    parameters: Mapping[str, Any] | None = None,
    segments: list[Mapping[str, Any]] | None = None,
    timeout_seconds: int = 900,
    max_output_bytes: int = 256 * 1024 * 1024,
    cancelled: Callable[[], bool] | None = None,
    process_runner: Callable[..., dict[str, Any]] = run_bounded_process,
) -> dict[str, Any]:
    if platform.system() != "Darwin" or platform.machine().casefold() not in {"arm64", "aarch64"}:
        raise TTSHyperfusionError("unsupported: IndexTTS MLX requires macOS on Apple Silicon")
    workspace = config.get("workspace")
    if not isinstance(workspace, str) or not workspace:
        raise TTSHyperfusionError("IndexTTS config must include the Muse workspace for GPU lease arbitration")
    return run_tts_under_gpu_lease(
        workspace, engine="index_mlx",
        operation=lambda: _synthesize_index_mlx_unleased(
            text, output_path, config=config, reference_audio=reference_audio,
            parameters=parameters, segments=segments, timeout_seconds=timeout_seconds,
            max_output_bytes=max_output_bytes, cancelled=cancelled, process_runner=process_runner,
        ),
        wait_timeout_seconds=min(timeout_seconds, 180),
    )
