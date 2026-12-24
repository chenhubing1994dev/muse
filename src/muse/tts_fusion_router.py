"""Unified TTS Super-Fusion Router for Muse with content-addressed SHA-256 caching.

Orchestrates:
- `OpenMOSS/MOSS-TTS` (`MOSS-VoiceGenerator`) — text-driven Voice Design & character emotion
- `OpenBMB/VoxCPM2` — Cantonese / 30-language natural TTS & reference voice cloning
- Graceful fallback hooks back to downstream engines (`CosyVoice3`, `canto-tts-onnx-segmented`,
  `piper_mandarin_cli`, `resilient_voice_synth`).

Performance features:
- Content-addressed 48 kHz WAV segment cache (`MUSE_TTS_CACHE_DIR`, default
  `~/.local/share/muse/tts_cache`) keyed by engine + text + language + voice_desc +
  reference audio SHA-256 + synthesis params (0 ms repeat synthesis).
- Batched single-worker synthesis per engine (loads each model ONCE per run).
- Telemetry in every response: `cache_hits`, `cache_misses`, `elapsed_ms`, `rtf`.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from muse.moss_voice_design_tts import (
    MOSS_VD_ALIASES,
    MOSS_VD_ENGINE_ID,
    preflight_moss_vd_runtime,
    synthesize_segments_with_moss_vd,
)
from muse.voxcpm2_tts import (
    VOXCPM2_ENGINE_ID,
    preflight_voxcpm2_runtime,
    synthesize_segments_with_voxcpm2,
)

VOXCPM2_ALIASES = frozenset({"voxcpm2", "voxcpm"})
FUSION_ALIASES = frozenset({"fusion", "super_fusion", "hyperfusion"})
AUTO_ALIASES = frozenset({"", "auto"})

TARGET_SAMPLE_RATE = 48_000


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_tts_cache_dir(cache_dir: str | Path | None = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir).expanduser()
    env_dir = os.environ.get("MUSE_TTS_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / ".local" / "share" / "muse" / "tts_cache"


def build_segment_cache_key(
    engine: str,
    seg: Mapping[str, Any],
    *,
    language: str,
    extra_params: Mapping[str, Any] | None = None,
) -> str:
    ref_path = str(seg.get("reference_wav_path") or seg.get("prompt_wav_path") or "").strip()
    ref_hash = ""
    if ref_path:
        rp = Path(ref_path).expanduser()
        if rp.is_file():
            ref_hash = _sha256_file(rp)
        else:
            ref_hash = f"path:{ref_path}"
    payload = {
        "v": 1,
        "engine": str(engine),
        "language": str(language or "").strip().lower(),
        "text": str(seg.get("text") or "").strip(),
        "voice_desc": str(
            seg.get("voice_desc")
            or seg.get("style_prompt")
            or seg.get("persona_style_hint")
            or seg.get("tts_instruct")
            or ""
        ).strip(),
        "ref_hash": ref_hash,
        "prompt_text": str(seg.get("prompt_text") or "").strip(),
        "params": dict(extra_params or {}),
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def normalize_engine_preference(raw: str | None) -> str:
    val = str(raw or "").strip().lower()
    if val in AUTO_ALIASES:
        return "auto"
    if val in FUSION_ALIASES:
        return "fusion"
    if val in MOSS_VD_ALIASES:
        return "moss_vd"
    if val in VOXCPM2_ALIASES:
        return "voxcpm2"
    return val


def resolve_engine_preference(
    plan_state: Mapping[str, Any] | None = None,
    *,
    is_cantonese: bool = False,
) -> str:
    if plan_state and plan_state.get("tts_engine"):
        return normalize_engine_preference(str(plan_state.get("tts_engine")))
    env_global = os.environ.get("MUSE_TTS_ENGINE", "").strip()
    if env_global:
        return normalize_engine_preference(env_global)
    if is_cantonese:
        env_canto = os.environ.get("MUSE_CANTONESE_TTS_ENGINE", "").strip()
        if env_canto:
            return normalize_engine_preference(env_canto)
    return "auto"


def _segment_has_voice_design_prompt(seg: Mapping[str, Any]) -> bool:
    for key in ("voice_desc", "style_prompt", "persona_style_hint", "tts_instruct"):
        if str(seg.get(key) or "").strip():
            return True
    role = str(seg.get("role") or "").strip().lower()
    return role in {"character", "villain", "hero", "dramatic", "narrator_dramatic", "guest"}


def _segment_has_reference_audio(seg: Mapping[str, Any]) -> bool:
    return bool(str(seg.get("reference_wav_path") or seg.get("prompt_wav_path") or "").strip())


def select_engine_for_segment(
    seg: Mapping[str, Any],
    *,
    language: str,
    preference: str,
    moss_ready: bool,
    voxcpm2_ready: bool,
) -> str | None:
    """Return 'moss_vd', 'voxcpm2', or None (defer to downstream engines)."""
    pref = normalize_engine_preference(preference)
    if pref == "moss_vd":
        return "moss_vd" if moss_ready else None
    if pref == "voxcpm2":
        return "voxcpm2" if voxcpm2_ready else None
    if pref not in {"auto", "fusion"}:
        return None

    lang = str(language or "").strip().lower()
    is_canto = lang.startswith(("zh-hk", "zh_hk", "yue", "cantonese"))
    has_vd = _segment_has_voice_design_prompt(seg)
    has_ref = _segment_has_reference_audio(seg)

    if has_ref:
        if voxcpm2_ready:
            return "voxcpm2"
        return "moss_vd" if moss_ready else None
    if has_vd and not is_canto:
        if moss_ready:
            return "moss_vd"
        return "voxcpm2" if voxcpm2_ready else None
    if is_canto:
        if voxcpm2_ready:
            return "voxcpm2"
        return "moss_vd" if moss_ready else None
    if has_vd and moss_ready:
        return "moss_vd"
    if voxcpm2_ready:
        return "voxcpm2"
    if moss_ready:
        return "moss_vd"
    return None


_PROBE_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, dict[str, Any]]]] = {}
_PROBE_ENV_KEYS = (
    "MUSE_VOXCPM2_API_URL",
    "MUSE_VOXCPM2_MODEL_ID",
    "MUSE_VOXCPM2_PYTHON",
    "MUSE_VOXCPM2_DEVICE",
    "MUSE_VOXCPM2_DTYPE",
    "MUSE_MOSS_VD2_API_URL",
    "MUSE_MOSS_VD2_MODEL_ID",
    "MUSE_MOSS_VD2_PYTHON",
    "MUSE_MOSS_VD2_DEVICE",
    "MUSE_TTS_ENGINE",
)


def _probe_cache_key(workspace: str | Path | None) -> tuple[Any, ...]:
    ws_str = str(Path(workspace).expanduser().resolve()) if workspace else ""
    env_sig = tuple(os.environ.get(k, "") for k in _PROBE_ENV_KEYS)
    venv_mtimes: list[int] = []
    roots: list[Path] = []
    if workspace:
        roots.append(Path(workspace).expanduser())
    roots.append(Path(__file__).resolve().parents[2])
    for root in roots:
        py_bin = root / ".venv-voxcpm2" / "bin" / "python"
        try:
            venv_mtimes.append(py_bin.lstat().st_mtime_ns if py_bin.exists() else 0)
        except OSError:
            venv_mtimes.append(0)
    return (ws_str, env_sig, tuple(venv_mtimes))


def _default_probe_ttl_secs() -> float:
    raw = os.environ.get("MUSE_TTS_PROBE_TTL_SECS", "60").strip()
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 60.0


def probe_fusion_engines(
    workspace: str | Path | None = None,
    *,
    force_refresh: bool = False,
    ttl_secs: float | None = None,
) -> dict[str, dict[str, Any]]:
    ttl = _default_probe_ttl_secs() if ttl_secs is None else max(0.0, float(ttl_secs))
    key = _probe_cache_key(workspace)
    now = time.monotonic()
    if not force_refresh and ttl > 0:
        cached = _PROBE_CACHE.get(key)
        if cached is not None and (now - cached[0]) < ttl:
            return cached[1]
    result = {
        "voxcpm2": preflight_voxcpm2_runtime(workspace),
        "moss_vd": preflight_moss_vd_runtime(workspace),
    }
    if ttl > 0:
        _PROBE_CACHE[key] = (now, result)
    return result


def _extract_segment_wav_from_batch(batch_wav: Path, seg_meta: Mapping[str, Any], out_wav: Path) -> None:
    start_s = float(seg_meta.get("start_seconds") or 0.0)
    end_s = float(seg_meta.get("end_seconds") or 0.0)
    with wave.open(str(batch_wav), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        total = wf.getnframes()
        f_start = max(0, min(total, int(round(start_s * sr))))
        f_end = max(f_start, min(total, int(round(end_s * sr)))) if end_s > start_s else total
        wf.setpos(f_start)
        frames = wf.readframes(f_end - f_start)
    with wave.open(str(out_wav), "wb") as out_wf:
        out_wf.setnchannels(ch)
        out_wf.setsampwidth(sw)
        out_wf.setframerate(sr)
        out_wf.writeframes(frames)


def _stitch_segment_wavs_48k(
    segment_entries: list[tuple[dict[str, Any], Path, str]],
    output_wav: Path,
) -> tuple[list[dict[str, Any]], int]:
    """Concatenate 48 kHz mono PCM16 segment WAVs with real PCM pauses."""
    pcm_chunks: list[bytes] = []
    timed_segments: list[dict[str, Any]] = []
    cursor_sec = 0.0
    total_frames = 0

    for seg, wav_path, engine_label in segment_entries:
        with wave.open(str(wav_path), "rb") as wf:
            if wf.getframerate() != TARGET_SAMPLE_RATE or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                raise RuntimeError(
                    f"fusion stitch expected 48kHz mono PCM16 WAV from {engine_label}, "
                    f"got {wf.getframerate()}Hz/{wf.getnchannels()}ch/{wf.getsampwidth()*8}bit"
                )
            raw_pcm = wf.readframes(wf.getnframes())
            seg_frames = wf.getnframes()

        seg_dur = seg_frames / float(TARGET_SAMPLE_RATE)
        pause_ms = max(0, min(2000, int(seg.get("pause_after_ms", 240))))
        pause_frames = int(round(TARGET_SAMPLE_RATE * (pause_ms / 1000.0)))
        pause_pcm = b"\x00\x00" * pause_frames

        timed_segments.append({
            "text": str(seg.get("text") or "").strip(),
            "start_seconds": round(cursor_sec, 3),
            "end_seconds": round(cursor_sec + seg_dur, 3),
            "duration_seconds": round(seg_dur, 3),
            "pause_after_ms": pause_ms,
            "engine": engine_label,
        })
        pcm_chunks.append(raw_pcm)
        total_frames += seg_frames
        if pause_frames > 0:
            pcm_chunks.append(pause_pcm)
            total_frames += pause_frames
        cursor_sec += seg_dur + (pause_frames / float(TARGET_SAMPLE_RATE))

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".muse-fusion-", suffix=".wav", dir=output_wav.parent)
    os.close(fd)
    tmp_out = Path(tmp_name)
    try:
        with wave.open(str(tmp_out), "wb") as out_wf:
            out_wf.setnchannels(1)
            out_wf.setsampwidth(2)
            out_wf.setframerate(TARGET_SAMPLE_RATE)
            for chunk in pcm_chunks:
                out_wf.writeframes(chunk)
        os.replace(tmp_out, output_wav)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)
    return timed_segments, total_frames


def synthesize_with_fusion_router(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: str | Path,
    *,
    workspace: str | Path | None = None,
    language: str = "zh-HK",
    preference: str = "auto",
    cache_dir: str | Path | None = None,
    enable_cache: bool = True,
    moss_synth_fn: Callable[..., dict[str, Any]] | None = None,
    voxcpm2_synth_fn: Callable[..., dict[str, Any]] | None = None,
    probes: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Run super-fusion synthesis with SHA-256 caching and batched per-engine loading."""
    t_start = time.perf_counter()
    segments = [dict(s) for s in segment_payload if str(s.get("text") or "").strip()]
    if not segments:
        raise ValueError("segment_payload must contain at least one non-empty text segment")

    pref = normalize_engine_preference(preference)
    if pref not in {"auto", "fusion", "moss_vd", "voxcpm2"}:
        return None

    status = probes if probes is not None else probe_fusion_engines(workspace)
    moss_ready = bool((status.get("moss_vd") or {}).get("ready"))
    vox_ready = bool((status.get("voxcpm2") or {}).get("ready"))

    if pref == "moss_vd" and not moss_ready:
        raise RuntimeError(f"MOSS-VoiceGenerator runtime is not ready: {status.get('moss_vd')}")
    if pref == "voxcpm2" and not vox_ready:
        raise RuntimeError(f"VoxCPM2 runtime is not ready: {status.get('voxcpm2')}")
    if not moss_ready and not vox_ready:
        return None

    moss_fn = moss_synth_fn or synthesize_segments_with_moss_vd
    vox_fn = voxcpm2_synth_fn or synthesize_segments_with_voxcpm2
    out_path = Path(output_wav).expanduser().resolve()
    cdir = resolve_tts_cache_dir(cache_dir)
    if enable_cache:
        cdir.mkdir(parents=True, exist_ok=True)

    plan: list[tuple[int, dict[str, Any], str, str]] = []
    for idx, seg in enumerate(segments):
        chosen = select_engine_for_segment(
            seg,
            language=language,
            preference=pref,
            moss_ready=moss_ready,
            voxcpm2_ready=vox_ready,
        )
        if chosen is None:
            return None
        ck = build_segment_cache_key(chosen, seg, language=language)
        plan.append((idx, seg, chosen, ck))

    cache_hits = 0
    cache_misses = 0
    resolved_paths: dict[int, tuple[Path, str]] = {}
    missing_by_engine: dict[str, list[tuple[int, dict[str, Any], str]]] = {}
    precisions_used: dict[str, str] = {}
    devices_used: dict[str, str] = {}

    with tempfile.TemporaryDirectory(prefix="muse-tts-fusion-") as tmp_str:
        tmp_dir = Path(tmp_str)

        # 1. Check content-addressed cache first (0 ms hits)
        for idx, seg, eng, ck in plan:
            cached_wav = cdir / f"{ck}.wav"
            if enable_cache and cached_wav.is_file() and cached_wav.stat().st_size >= 44:
                resolved_paths[idx] = (cached_wav, MOSS_VD_ENGINE_ID if eng == "moss_vd" else VOXCPM2_ENGINE_ID)
                cache_hits += 1
            else:
                missing_by_engine.setdefault(eng, []).append((idx, seg, ck))
                cache_misses += 1

        # 2. Batch-synthesize missing segments per engine (ONE model load per engine!)
        for eng, batch_items in missing_by_engine.items():
            batch_payload = [{**seg, "pause_after_ms": 0} for _, seg, _ in batch_items]
            batch_out = tmp_dir / f"batch_{eng}.wav"
            actual_eng = MOSS_VD_ENGINE_ID if eng == "moss_vd" else VOXCPM2_ENGINE_ID
            try:
                if eng == "moss_vd":
                    res = moss_fn(batch_payload, batch_out, workspace=workspace, language=language) or {}
                else:
                    res = vox_fn(batch_payload, batch_out, workspace=workspace, language=language) or {}
            except Exception:
                # Hot standby failover to the other ready engine
                if eng == "moss_vd" and vox_ready and pref != "moss_vd":
                    res = vox_fn(batch_payload, batch_out, workspace=workspace, language=language) or {}
                    actual_eng = VOXCPM2_ENGINE_ID
                elif eng == "voxcpm2" and moss_ready and pref != "voxcpm2":
                    res = moss_fn(batch_payload, batch_out, workspace=workspace, language=language) or {}
                    actual_eng = MOSS_VD_ENGINE_ID
                else:
                    raise

            if res.get("precision"):
                precisions_used[actual_eng] = str(res["precision"])
            if res.get("device"):
                devices_used[actual_eng] = str(res["device"])

            seg_metas = res.get("segments") if isinstance(res.get("segments"), list) else []
            for local_i, (orig_idx, _seg, ck) in enumerate(batch_items):
                seg_wav = tmp_dir / f"seg_{orig_idx:03d}_{actual_eng}.wav"
                if len(batch_items) == 1:
                    shutil.copyfile(batch_out, seg_wav)
                elif len(seg_metas) == len(batch_items):
                    _extract_segment_wav_from_batch(batch_out, seg_metas[local_i], seg_wav)
                else:
                    # Fallback if mocked/external synth didn't return segment timestamps
                    single_res = (
                        moss_fn([{**_seg, "pause_after_ms": 0}], seg_wav, workspace=workspace, language=language)
                        if actual_eng == MOSS_VD_ENGINE_ID
                        else vox_fn([{**_seg, "pause_after_ms": 0}], seg_wav, workspace=workspace, language=language)
                    ) or {}
                    _ = single_res

                if enable_cache and seg_wav.is_file() and seg_wav.stat().st_size >= 44:
                    cached_target = cdir / f"{ck}.wav"
                    tmp_cache = cdir / f".{ck}.{os.getpid()}.tmp.wav"
                    shutil.copyfile(seg_wav, tmp_cache)
                    os.replace(tmp_cache, cached_target)

                resolved_paths[orig_idx] = (seg_wav, actual_eng)

        # 3. Stitch in original order with real PCM silence pauses
        entries: list[tuple[dict[str, Any], Path, str]] = []
        used_engines: list[str] = []
        for idx, seg, _eng, _ck in plan:
            wav_p, actual_eng = resolved_paths[idx]
            entries.append((seg, wav_p, actual_eng))
            if actual_eng not in used_engines:
                used_engines.append(actual_eng)

        timed_segments, total_frames = _stitch_segment_wavs_48k(entries, out_path)

    duration_s = round(total_frames / float(TARGET_SAMPLE_RATE), 3)
    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    rtf = round((elapsed_ms / 1000.0) / duration_s, 4) if duration_s > 0 else 0.0

    return {
        "engine": "tts_fusion" if len(used_engines) > 1 or pref == "fusion" else used_engines[0],
        "engines_used": used_engines,
        "fusion_mode": pref,
        "language": language,
        "precision": precisions_used or {"default": "cached" if cache_hits and not cache_misses else "unknown"},
        "device": devices_used or {"default": "cached" if cache_hits and not cache_misses else "unknown"},
        "sample_rate": TARGET_SAMPLE_RATE,
        "channels": 1,
        "frames": total_frames,
        "duration_seconds": duration_s,
        "elapsed_ms": elapsed_ms,
        "rtf": rtf,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "cache_stats": {"enabled": enable_cache, "hits": cache_hits, "misses": cache_misses, "dir": str(cdir)},
        "audio_sha256": _sha256_file(out_path),
        "output": str(out_path),
        "segments": timed_segments,
    }
