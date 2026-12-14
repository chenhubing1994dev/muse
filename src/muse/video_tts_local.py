"""Local TTS path resolution, Cantonese prosody enrichment, and Mandarin Piper synthesis."""
from __future__ import annotations

import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Sequence

from muse.media import discover_media_tools
from muse.process_utils import no_console_window_kwargs


def enrich_cantonese_narration_segments(
    scenes: Sequence[dict[str, Any]],
    timed_segments: Sequence[dict[str, Any]],
    *,
    boundary_window_seconds: float = 0.6,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate optional Cantonese Jyutping annotations and snap cuts to human-confirmed prosodic boundaries.

    Preserves conservative linguistics contracts:
    - Never guesses Jyutping from characters; only validates explicit `jyutping_hint` via `muse.jyutping.parse_jyutping`
      and fails closed (`ValueError`) on malformed Jyutping.
    - Never auto-detects acoustic boundaries; delegates cut snapping to `muse.prosodic_boundary.snap_cut_to_verified_boundary`
      (requiring `semantic_boundary_confirmed=True`, non-pitch cue, and `continuity_risk != 'high'`).
    """
    from muse.jyutping import JyutpingError, parse_jyutping
    from muse.prosodic_boundary import snap_cut_to_verified_boundary

    adjusted = [dict(seg) for seg in timed_segments]
    jyutping_reports: list[dict[str, Any]] = []
    boundary_snaps: list[dict[str, Any]] = []

    for idx, (sc, seg) in enumerate(zip(scenes, adjusted)):
        hint = sc.get("jyutping_hint")
        if hint is not None and str(hint).strip():
            try:
                syllables = parse_jyutping(str(hint))
            except JyutpingError as exc:
                raise ValueError(f"invalid jyutping_hint for scene {sc.get('id', idx)}: {exc}") from exc
            meta = {
                "scene_id": str(sc.get("id", idx)),
                "syllable_count": len(syllables),
                "checked_tone_count": sum(1 for s in syllables if s.checked),
                "tones": [s.tone for s in syllables],
            }
            seg["jyutping"] = meta
            jyutping_reports.append(meta)

    for idx in range(min(len(scenes), len(adjusted)) - 1):
        sc = scenes[idx]
        candidates = sc.get("boundary_candidates")
        if not candidates:
            continue
        left = adjusted[idx]
        right = adjusted[idx + 1]
        planned_cut = float(left["end_seconds"])
        snap_res = snap_cut_to_verified_boundary(
            planned_cut,
            candidates,
            window_seconds=boundary_window_seconds,
        )
        applied = False
        if snap_res.get("snapped") is True:
            new_cut = float(snap_res["cut_seconds"])
            left_start = float(left["start_seconds"])
            right_end = float(right["end_seconds"])
            if left_start + 0.4 <= new_cut <= right_end - 0.4:
                left["end_seconds"] = round(new_cut, 3)
                left["duration_seconds"] = round(new_cut - left_start, 3)
                right["start_seconds"] = round(new_cut, 3)
                right["duration_seconds"] = round(right_end - new_cut, 3)
                applied = True
        boundary_snaps.append({
            "after_scene_id": str(sc.get("id", idx)),
            "snapped": bool(snap_res.get("snapped")),
            "applied": applied,
            "original_cut_seconds": snap_res.get("original_cut_seconds"),
            "cut_seconds": left["end_seconds"],
            "reason": snap_res.get("reason"),
        })

    provenance = {
        "jyutping_validated_scenes": len(jyutping_reports),
        "jyutping_reports": jyutping_reports,
        "boundary_checks": len(boundary_snaps),
        "boundaries_snapped": sum(1 for b in boundary_snaps if b["applied"]),
        "boundary_snaps": boundary_snaps,
    }
    return adjusted, provenance



def _measure_wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    if rate <= 0 or frames <= 0:
        raise ValueError(f"invalid wav duration for {wav_path}")
    return round(frames / float(rate), 6)



def _resolve_cantonese_tts_paths(
    workspace: Path,
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
) -> tuple[Path, Path]:
    """Resolve local Cantonese TTS runtime paths with explicit -> env -> workspace -> repo-root fallback."""
    ws = Path(workspace).resolve()
    repo_root = Path(__file__).resolve().parents[2]

    if tts_packages_dir is not None:
        pkg_dir = Path(tts_packages_dir).resolve()
    else:
        env_pkg = os.environ.get("MUSE_CANTO_TTS_PACKAGES_DIR", "").strip()
        if env_pkg:
            pkg_dir = Path(env_pkg).expanduser().resolve()
        elif (ws / ".muse-canto-tts-py314").is_dir():
            pkg_dir = ws / ".muse-canto-tts-py314"
        elif (repo_root / ".muse-canto-tts-py314").is_dir():
            pkg_dir = repo_root / ".muse-canto-tts-py314"
        else:
            pkg_dir = ws / ".muse-canto-tts-py314"

    if tts_model_dir is not None:
        mdl_dir = Path(tts_model_dir).resolve()
    else:
        env_mdl = os.environ.get("MUSE_CANTO_TTS_MODEL_DIR", "").strip()
        if env_mdl:
            mdl_dir = Path(env_mdl).expanduser().resolve()
        elif (ws / "data" / "models" / "canto-tts-nano").is_dir():
            mdl_dir = ws / "data" / "models" / "canto-tts-nano"
        elif (repo_root / "data" / "models" / "canto-tts-nano").is_dir():
            mdl_dir = repo_root / "data" / "models" / "canto-tts-nano"
        else:
            mdl_dir = ws / "data" / "models" / "canto-tts-nano"

    return pkg_dir, mdl_dir



def _resolve_mandarin_piper_paths(
    workspace: Path,
    piper_executable: str | Path | None = None,
    piper_model: str | Path | None = None,
) -> tuple[Path | None, Path | None]:
    """Resolve local Mandarin Piper CLI executable and Chinese .onnx voice model."""
    ws = Path(workspace).resolve()
    repo_root = Path(__file__).resolve().parents[2]
    inv = discover_media_tools()
    tools_by_id = {t.tool_id: t for t in inv.tools}

    exe_path: Path | None = None
    if piper_executable is not None:
        cand = Path(piper_executable).expanduser().resolve()
        if cand.is_file():
            exe_path = cand
    else:
        env_exe = os.environ.get("MUSE_PIPER_EXECUTABLE", "").strip()
        if env_exe:
            cand = Path(env_exe).expanduser().resolve()
            if cand.is_file():
                exe_path = cand
        if exe_path is None and "piper_tts" in tools_by_id:
            cand = Path(tools_by_id["piper_tts"].executable).expanduser()
            if cand.is_file():
                exe_path = cand.resolve()

    model_path: Path | None = None
    model_candidates: list[Path] = []
    if piper_model is not None:
        model_candidates.append(Path(piper_model).expanduser())
    env_mdl = os.environ.get("MUSE_PIPER_MODEL", "").strip()
    if env_mdl:
        model_candidates.append(Path(env_mdl).expanduser())
    search_dirs: list[Path] = [
        ws / "data" / "models" / "piper",
        repo_root / "data" / "models" / "piper",
    ]
    if exe_path is not None and len(exe_path.parents) >= 3:
        search_dirs.append(exe_path.parents[2] / "models")
    for sdir in search_dirs:
        if sdir.is_dir():
            preferred = sdir / "zh_CN-huayan-medium.onnx"
            if preferred.is_file():
                model_candidates.append(preferred)
            for onnx in sorted(sdir.glob("zh_CN*.onnx")):
                if onnx not in model_candidates:
                    model_candidates.append(onnx)
            for onnx in sorted(sdir.glob("*.onnx")):
                if onnx not in model_candidates:
                    model_candidates.append(onnx)

    for cand in model_candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved.is_file() and Path(f"{resolved}.json").is_file():
            model_path = resolved
            break

    return exe_path, model_path



def _resolve_cosyvoice_paths(workspace: Path) -> dict[str, Any]:
    """Resolve locally installed Fun-CosyVoice3 assets without network downloads."""
    from muse.cosyvoice_tts import resolve_cosyvoice_paths

    return resolve_cosyvoice_paths(workspace)


def _synthesize_segments_with_cosyvoice3(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: Path,
    *,
    workspace: Path,
    language: str = "zh-CN",
    cache: Any | None = None,
) -> dict[str, Any]:
    """Synthesize ordered narration segments via local Fun-CosyVoice3 in one warm batch."""
    from muse.cosyvoice_tts import synthesize_segments_with_cosyvoice3

    return synthesize_segments_with_cosyvoice3(
        segment_payload,
        output_wav,
        workspace=workspace,
        language=language,
        cache=cache,
    )


def _synthesize_mandarin_segments_with_piper(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: Path,
    *,
    executable: Path,
    model_path: Path,
    cache: Any | None = None,
    max_workers: int | None = None,
    length_scale: float = 0.96,
    noise_scale: float = 0.72,
    noise_w_scale: float = 0.85,
    sentence_silence: float = 0.22,
) -> dict[str, Any]:
    """Synthesize ordered Mandarin narration segments with local Piper CLI and stitch into one WAV.

    Uses content-hash segment caching (L1) and a resource-bounded parallel worker pool
    (respecting Muse's >=50% host CPU headroom ceiling) while stitching PCM in exact scene order.
    """
    from concurrent.futures import ThreadPoolExecutor
    from muse.piper_tts import synthesize_with_cli
    from muse.video_compose_quality import compute_bounded_scene_workers
    from muse.video_scene_cache import build_tts_segment_cache_key, file_stat_fingerprint

    output_wav = Path(output_wav).resolve()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    model_fp = file_stat_fingerprint(model_path)

    active_items: list[tuple[int, str, int, str]] = []
    for idx, item in enumerate(segment_payload, start=1):
        text = str(item.get("text") or "").strip()
        pause_ms = max(0, int(item.get("pause_after_ms", 240)))
        if not text:
            continue
        cache_key = build_tts_segment_cache_key(
            engine="piper_mandarin_cli",
            model_fingerprint=model_fp,
            language="zh-cn",
            text=text,
            pause_after_ms=pause_ms,
            quality=f"natural_v2:ls={length_scale:.2f}:ns={noise_scale:.2f}:nw={noise_w_scale:.2f}:ss={sentence_silence:.2f}",
        )
        active_items.append((idx, text, pause_ms, cache_key))

    if not active_items:
        raise RuntimeError("Piper Mandarin synthesis produced no audio segments")

    pcm_chunks: list[bytes] = []
    timed_segments: list[dict[str, Any]] = []
    sample_rate: int | None = None
    channels = 1
    sample_width = 2
    cursor = 0.0
    cache_hits = 0
    cache_misses = 0

    with tempfile.TemporaryDirectory(prefix="muse_piper_segs_") as seg_tmp:
        tmp_dir = Path(seg_tmp)
        seg_paths: dict[int, Path] = {}
        miss_jobs: list[tuple[int, str, Path, str]] = []

        for idx, text, _pause_ms, cache_key in active_items:
            seg_wav = tmp_dir / f"seg_{idx:03d}.wav"
            seg_paths[idx] = seg_wav
            hit = (
                cache.get("tts_segments", cache_key, seg_wav, primary_ext=".wav")
                if cache is not None
                else None
            )
            if hit is not None and seg_wav.is_file() and seg_wav.stat().st_size >= 44:
                cache_hits += 1
            else:
                cache_misses += 1
                miss_jobs.append((idx, text, seg_wav, cache_key))

        tts_workers = compute_bounded_scene_workers(len(miss_jobs), max_workers) if miss_jobs else 0

        def _synth_one(job: tuple[int, str, Path, str]) -> None:
            _s_idx, s_text, s_wav, s_key = job
            synthesize_with_cli(
                s_text,
                model_path,
                s_wav,
                executable=executable,
                length_scale=length_scale,
                noise_scale=noise_scale,
                noise_w_scale=noise_w_scale,
                sentence_silence=sentence_silence,
            )
            if cache is not None and s_wav.is_file() and s_wav.stat().st_size >= 44:
                cache.put(
                    "tts_segments",
                    s_key,
                    s_wav,
                    primary_ext=".wav",
                    metadata={"engine": "piper_mandarin_cli", "language": "zh-cn"},
                )

        if len(miss_jobs) == 1 or tts_workers <= 1:
            for job in miss_jobs:
                _synth_one(job)
        elif miss_jobs:
            with ThreadPoolExecutor(max_workers=tts_workers) as pool:
                list(pool.map(_synth_one, miss_jobs))

        for idx, _text, pause_ms, _cache_key in active_items:
            seg_wav = seg_paths[idx]
            with wave.open(str(seg_wav), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                raw = wf.readframes(wf.getnframes())
            if sample_rate is None:
                sample_rate, channels, sample_width = sr, ch, sw
            elif sr != sample_rate or ch != channels or sw != sample_width:
                raise RuntimeError(f"Piper segment {idx} format mismatch: {sr}Hz/{ch}ch/{sw}B vs {sample_rate}Hz")
            speech_dur = len(raw) / float(sample_rate * channels * sample_width)
            pause_frames = int(round(sample_rate * (pause_ms / 1000.0)))
            silence = b"\x00" * (pause_frames * channels * sample_width)
            pcm_chunks.append(raw)
            if silence:
                pcm_chunks.append(silence)
            seg_dur = speech_dur + (pause_frames / float(sample_rate))
            timed_segments.append({
                "start_seconds": round(cursor, 3),
                "end_seconds": round(cursor + seg_dur, 3),
                "duration_seconds": round(seg_dur, 3),
            })
            cursor += seg_dur

    if not pcm_chunks or sample_rate is None:
        raise RuntimeError("Piper Mandarin synthesis produced no audio segments")

    with wave.open(str(output_wav), "wb") as out_wf:
        out_wf.setnchannels(channels)
        out_wf.setsampwidth(sample_width)
        out_wf.setframerate(sample_rate)
        for chunk in pcm_chunks:
            out_wf.writeframes(chunk)

    return {
        "engine": "piper_mandarin_cli",
        "model": str(model_path),
        "executable": str(executable),
        "sample_rate": sample_rate,
        "segments": timed_segments,
        "tts_worker_count": tts_workers,
        "cache_stats": {
            "enabled": bool(cache is not None and getattr(cache, "enabled", False)),
            "hits": cache_hits,
            "misses": cache_misses,
        },
    }

