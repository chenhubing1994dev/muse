"""Optional SoulX-Podcast synchronous CLI adapter; no upstream task queue/API."""
from __future__ import annotations

import json
import platform
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.error_journal import record_suppressed_error
from muse.tts_hyperfusion import (
    SOULX_CODE_REPOSITORY, SOULX_CODE_REVISION,
    SOULX_DIALECT_MODEL_REPOSITORY, SOULX_DIALECT_MODEL_REVISION,
    SOULX_LICENSE, SOULX_MODEL_REPOSITORY, SOULX_MODEL_REVISION,
    TTSHyperfusionError, build_afftdn_command, build_tts_manifest,
    probe_tts_engine, run_bounded_process, run_tts_under_gpu_lease,
    validate_output_file, validate_reference_audio_record, validate_soulx_dialogue,
)

def _read_marker(path: Path, expected: str, label: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise TTSHyperfusionError(f"{label} revision marker is missing")
    observed = path.read_text(encoding="utf-8").strip()
    if observed != expected:
        raise TTSHyperfusionError(f"{label} revision marker mismatch: expected {expected}")


def _resolve_config(config: Mapping[str, Any]) -> dict[str, Any]:
    required = ("code_dir", "model_dir", "python_executable", "code_revision", "model_revision")
    if any(not isinstance(config.get(name), str) or not config[name].strip() for name in required):
        raise TTSHyperfusionError("SoulX config requires code/model dirs, Python and fixed revisions")
    variant = config.get("model_variant", "base")
    if variant not in {"base", "dialect"}:
        raise TTSHyperfusionError("SoulX model_variant must be base or dialect")
    expected_model_revision = SOULX_DIALECT_MODEL_REVISION if variant == "dialect" else SOULX_MODEL_REVISION
    code_dir = Path(config["code_dir"]).expanduser()
    model_dir = Path(config["model_dir"]).expanduser()
    python_executable = Path(config["python_executable"]).expanduser()
    for label, path in (("SoulX code", code_dir), ("SoulX model", model_dir)):
        if path.is_symlink() or not path.is_dir() or any(parent.is_symlink() for parent in path.parents):
            raise TTSHyperfusionError(f"{label} directory is missing or unsafe")
    if python_executable.is_symlink() or not python_executable.is_file():
        raise TTSHyperfusionError("SoulX isolated Python executable is missing or unsafe")
    if config["code_revision"] != SOULX_CODE_REVISION or config["model_revision"] != expected_model_revision:
        raise TTSHyperfusionError("SoulX configured code/model revision does not match the pinned revision")
    _read_marker(code_dir / "MUSE_UPSTREAM_REVISION", SOULX_CODE_REVISION, "SoulX code")
    _read_marker(model_dir / "MUSE_MODEL_REVISION", expected_model_revision, "SoulX model")
    license_path = Path(str(config.get("license_path") or (code_dir / "LICENSE"))).expanduser()
    if license_path.is_symlink() or not license_path.is_file():
        raise TTSHyperfusionError("SoulX Apache-2.0 LICENSE file is missing")
    if "apache license" not in license_path.read_text(encoding="utf-8").casefold():
        raise TTSHyperfusionError("SoulX LICENSE content is not Apache License 2.0")
    return {
        **dict(config),
        "model_variant": variant,
        "code_dir": code_dir.resolve(),
        "model_dir": model_dir.resolve(),
        "python_executable": python_executable.resolve(),
        "license_path": license_path.resolve(),
        "model_revision": expected_model_revision,
    }


def _query_runtime(
    python_executable: Path,
    *,
    timeout_seconds: int,
    process_runner: Callable[..., dict[str, Any]],
) -> tuple[set[str], bool]:
    probe_code = (
        "import importlib.util,json\n"
        "mods=['torch','torchaudio','triton','transformers','s3tokenizer','librosa','diffusers','accelerate']\n"
        "present=[m for m in mods if importlib.util.find_spec(m) is not None]\n"
        "cuda=False\n"
        "try:\n import torch; cuda=bool(torch.cuda.is_available())\n"
        "except Exception: pass\n"
        "print(json.dumps({'dependencies':present,'cuda_available':cuda}))\n"
    )
    result = process_runner(
        [str(python_executable), "-c", probe_code],
        timeout_seconds=timeout_seconds, max_log_bytes=32 * 1024,
    )
    if result["returncode"] != 0:
        raise TTSHyperfusionError("SoulX isolated Python dependency probe failed")
    try:
        data = json.loads(result["stdout"].strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as exc:
        raise TTSHyperfusionError("SoulX isolated Python probe returned invalid JSON") from exc
    return set(data.get("dependencies", [])), data.get("cuda_available") is True


def _synthesize_soulx_podcast_unleased(
    dialogue_script: Mapping[str, Any],
    output_path: str | Path,
    *,
    config: Mapping[str, Any],
    reference_audio_sources: Mapping[str, Mapping[str, Any]],
    timeout_seconds: int = 1800,
    probe_timeout_seconds: int = 45,
    max_output_bytes: int = 512 * 1024 * 1024,
    cancelled: Callable[[], bool] | None = None,    process_runner: Callable[..., dict[str, Any]] = run_bounded_process,
) -> dict[str, Any]:
    resolved = _resolve_config(config)
    if platform.system() != "Linux":
        raise TTSHyperfusionError("unsupported: SoulX-Podcast pinned runtime is Linux + CUDA only")
    if not isinstance(reference_audio_sources, Mapping):
        raise TTSHyperfusionError("SoulX requires one reference audio provenance record per speaker")
    dialogue = validate_soulx_dialogue(dialogue_script)
    if set(reference_audio_sources) != set(dialogue["speakers"]):
        raise TTSHyperfusionError("SoulX reference audio records must exactly match dialogue speaker ids")

    reference_records = []
    for speaker_id, source in reference_audio_sources.items():
        reference = validate_reference_audio_record(source)
        if Path(dialogue["speakers"][speaker_id]["prompt_audio"]).resolve() != Path(reference["path"]):
            raise TTSHyperfusionError(f"{speaker_id} prompt_audio path does not match its verified source record")
        reference_records.append({"speaker_id": speaker_id, **reference})

    dialect_required = any(
        item.get("dialect_prompt", "").strip()
        or any(tag in " ".join(turn[1] for turn in dialogue["text"]) for tag in ("<|Yue|>", "<|Sichuan|>", "<|Henan|>"))
        for item in dialogue["speakers"].values()
    )
    if dialect_required and resolved["model_variant"] != "dialect":
        raise TTSHyperfusionError("SoulX dialect tags require the pinned SoulX-Podcast-1.7B-dialect checkpoint")
    if dialect_required:
        for speaker_id, speaker in dialogue["speakers"].items():
            if speaker.get("dialect_prompt") and not any(
                tag in speaker["dialect_prompt"] for tag in ("<|Yue|>", "<|Sichuan|>", "<|Henan|>")
            ):
                raise ValueError(f"{speaker_id} dialect_prompt must identify the selected dialect")

    dependencies, cuda_available = _query_runtime(
        resolved["python_executable"], timeout_seconds=probe_timeout_seconds,
        process_runner=process_runner,
    )
    runtime = probe_tts_engine(
        "soulx_podcast", model_variant=resolved["model_variant"],
        platform=platform.system(), machine=platform.machine(),
        dependencies=dependencies, code_revision=resolved["code_revision"],
        model_revision=resolved["model_revision"], license_path=resolved["license_path"],
        cuda_available=cuda_available,
    )
    if runtime["status"] != "ready":
        raise TTSHyperfusionError("SoulX runtime " + runtime["status"] + ": " + "; ".join(runtime["reasons"]))

    seed = resolved.get("seed", 1988)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1:
        raise ValueError("SoulX seed must be an unsigned 32-bit integer")
    if resolved.get("llm_engine", "hf") != "hf":
        raise ValueError("Muse SoulX adapter only permits the synchronous HF CLI; vLLM/API modes are not enabled")
    if resolved.get("fp16_flow", False) not in (True, False):
        raise ValueError("SoulX fp16_flow must be a boolean")

    output = Path(output_path)
    if output.exists() or output.is_symlink() or output.suffix.casefold() != ".wav":
        raise TTSHyperfusionError("SoulX output must be a new .wav path")
    if not output.parent.is_dir() or output.parent.is_symlink():
        raise TTSHyperfusionError("SoulX output directory must already exist")
    cli_path = resolved["code_dir"] / "cli" / "podcast.py"
    if cli_path.is_symlink() or not cli_path.is_file():
        raise TTSHyperfusionError("pinned SoulX synchronous podcast CLI is missing")

    with tempfile.TemporaryDirectory(prefix=".muse-soulx-", dir=str(output.parent)) as temp:
        temp_root = Path(temp)
        script_path = temp_root / "dialogue.json"
        raw_output = temp_root / "voiceover.raw.wav"
        script_path.write_text(
            json.dumps(dialogue, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        argv = [
            str(resolved["python_executable"]), str(cli_path),
            "--json_path", str(script_path),
            "--model_path", str(resolved["model_dir"]),
            "--output_path", str(raw_output),
            "--llm_engine", "hf",
            "--seed", str(seed),
        ]
        if resolved.get("fp16_flow") is True:
            argv.append("--fp16_flow")
        result = process_runner(
            argv, timeout_seconds=timeout_seconds, max_log_bytes=256 * 1024,
            cwd=resolved["code_dir"], cancelled=cancelled,
        )
        if result["returncode"] != 0:
            raise TTSHyperfusionError("SoulX generation failed: " + result.get("stderr", "")[-1000:])
        raw_fact = validate_output_file(raw_output, max_bytes=max_output_bytes)
        ffmpeg = str(resolved.get("ffmpeg_path") or "ffmpeg")
        if resolved.get("afftdn", True):
            argv = build_afftdn_command(ffmpeg, raw_output, output, resolved.get("afftdn_parameters"))
            denoise_result = process_runner(
                argv, timeout_seconds=timeout_seconds, max_log_bytes=128 * 1024,
                cwd=temp_root, cancelled=cancelled,
            )
            if denoise_result["returncode"] != 0:
                raise TTSHyperfusionError("SoulX FFmpeg afftdn post-processing failed closed")
            denoise_fact = {
                "status": "completed", "filter": "afftdn",
                "parameters": dict(resolved.get("afftdn_parameters") or {}),
                "defaults": True if not resolved.get("afftdn_parameters") else False,
                "calibration_status": "uncalibrated",
                "source_audio_sha256": raw_fact["sha256"],
            }
        else:
            output.write_bytes(raw_output.read_bytes())
            denoise_fact = {"status": "not_requested", "calibration_status": "not_applicable"}
        output_fact = validate_output_file(output, max_bytes=max_output_bytes)

    model_repo = SOULX_DIALECT_MODEL_REPOSITORY if resolved["model_variant"] == "dialect" else SOULX_MODEL_REPOSITORY
    manifest = build_tts_manifest(
        engine="soulx_podcast", model_repo=model_repo, model_revision=resolved["model_revision"],
        license_name=SOULX_LICENSE, parameters={
            "seed": seed, "llm_engine": "hf", "fp16_flow": bool(resolved.get("fp16_flow", False)),
            "dialect_model": resolved["model_variant"],
            "speaker_count": len(dialogue["speakers"]), "turn_count": len(dialogue["text"]),
            "paralinguistic_tags": sorted({
                tag for _, text in dialogue["text"]
                for tag in ("<|laughter|>", "<|sigh|>", "<|breathing|>", "<|coughing|>", "<|throat_clearing|>")
                if tag in text
            }),
        },
        seed=seed, output_path=output,
        reference_audio_sources=reference_records,
        extra={
            "code_repository": SOULX_CODE_REPOSITORY, "code_revision": SOULX_CODE_REVISION,
            "language": "yue" if dialect_required else "multilingual",
            "sample_rate": output_fact["sample_rate"], "segment_count": len(dialogue["text"]),
            "speaker_count": len(dialogue["speakers"]), "raw_audio_sha256": raw_fact["sha256"],
            "afftdn": denoise_fact,
            "backend_capabilities": [
                "multispeaker_longform", "zero_shot_voice_cloning", "cantonese_yue",
                "mandarin", "english", "sichuanese", "henanese", "paralinguistic_tags",
            ],
            "unsupported_controls": ["streaming", "per_turn_emotion_alpha", "guaranteed_real_time"],
            "api_async_used": False, "single_scheduler": "Muse Commander",
        },
    )
    manifest["bytes"] = output_fact["bytes"]
    manifest["duration_seconds"] = output_fact["duration_seconds"]
    manifest["frames"] = output_fact["frames"]
    manifest["channels"] = output_fact["channels"]
    return manifest


def _soulx_cuda_available() -> bool:
    """Return false unless this optional adapter has a usable CUDA runtime."""
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception as exc:
        record_suppressed_error("tts_soulx_podcast._soulx_cuda_available", exc)
        return False


def synthesize_soulx_podcast(
    dialogue_script: Mapping[str, Any],
    output_path: str | Path,
    *,
    config: Mapping[str, Any],
    reference_audio_sources: Mapping[str, Mapping[str, Any]],
    timeout_seconds: int = 1800,
    probe_timeout_seconds: int = 45,
    max_output_bytes: int = 512 * 1024 * 1024,
    cancelled: Callable[[], bool] | None = None,
    process_runner: Callable[..., dict[str, Any]] = run_bounded_process,
) -> dict[str, Any]:
    if platform.system() != "Linux" or not _soulx_cuda_available():
        raise TTSHyperfusionError("unsupported: SoulX-Podcast pinned runtime requires Linux + CUDA")
    workspace = config.get("workspace")
    if not isinstance(workspace, str) or not workspace:
        raise TTSHyperfusionError("SoulX config must include the Muse workspace for GPU lease arbitration")
    return run_tts_under_gpu_lease(
        workspace, engine="soulx_podcast",
        operation=lambda: _synthesize_soulx_podcast_unleased(
            dialogue_script, output_path, config=config,
            reference_audio_sources=reference_audio_sources,
            timeout_seconds=timeout_seconds, probe_timeout_seconds=probe_timeout_seconds,
            max_output_bytes=max_output_bytes, cancelled=cancelled, process_runner=process_runner,
        ),
        wait_timeout_seconds=min(timeout_seconds, 180),
    )
