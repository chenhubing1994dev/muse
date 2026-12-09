"""Tests for One-Click Video content-hash caching, resource-bounded CPU budgets, and fused xfade+ASS."""
from __future__ import annotations

import math
import os
import struct
import time
import wave
from pathlib import Path
from unittest import mock

import pytest

from muse.video_compose_quality import (
    allocate_ffmpeg_threads,
    build_xfade_filter_complex,
    compute_bounded_scene_workers,
    compute_cpu_thread_budget,
)
from muse.video_scene_cache import (
    ContentHashVideoCache,
    build_audio_mix_cache_key,
    build_scene_clip_cache_key,
    build_tts_segment_cache_key,
)


def _write_test_wav(path: Path, *, duration_s: float = 1.2, freq_hz: float = 440.0, sample_rate: int = 22050) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(round(duration_s * sample_rate))
    samples = [
        int(12000 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        for i in range(n_frames)
    ]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{n_frames}h", *samples))


def test_cpu_thread_budget_enforces_half_core_ceiling() -> None:
    with mock.patch("os.cpu_count", return_value=12):
        budget = compute_cpu_thread_budget()
        assert budget == 6
        assert compute_cpu_thread_budget(10) == 6
        assert compute_cpu_thread_budget(3) == 3

        workers = compute_bounded_scene_workers(4)
        assert workers == 4
        threads = allocate_ffmpeg_threads(workers, budget)
        assert workers * threads <= budget

        workers_3 = compute_bounded_scene_workers(3)
        threads_3 = allocate_ffmpeg_threads(workers_3, budget)
        assert workers_3 == 3
        assert threads_3 == 2
        assert workers_3 * threads_3 == 6 <= budget

    with mock.patch("os.cpu_count", return_value=2):
        assert compute_cpu_thread_budget() == 1
        assert compute_bounded_scene_workers(4) == 1
        assert allocate_ffmpeg_threads(1, 1) == 1


def test_build_xfade_filter_complex_fuses_ass_expr() -> None:
    fc_plain, out_plain, dur_plain = build_xfade_filter_complex([3.0, 3.0], [0.35], fps=24)
    assert out_plain == "[vout]"
    assert "ass=" not in fc_plain
    assert fc_plain.endswith("format=yuv420p[vout]")

    fc_fused, out_fused, dur_fused = build_xfade_filter_complex(
        [3.0, 3.0],
        [0.35],
        fps=24,
        ass_filter_expr="ass='C\\:/tmp/subtitles.ass'",
    )
    assert out_fused == "[vout]"
    assert dur_fused == dur_plain
    assert "ass='C\\:/tmp/subtitles.ass',format=yuv420p[vout]" in fc_fused


def test_content_hash_cache_put_get_companion_and_tamper_detection(tmp_path: Path) -> None:
    cache = ContentHashVideoCache(tmp_path / "cache", enabled=True, max_bytes=10 * 1024 * 1024, max_entries=16)
    src_mp4 = tmp_path / "src.mp4"
    src_png = tmp_path / "src.png"
    src_mp4.write_bytes(b"fake-mp4-bytes-0001")
    src_png.write_bytes(b"fake-png-bytes-0001")

    key = build_scene_clip_cache_key(
        source_kind="pil",
        width=1080,
        height=1920,
        fps=24,
        duration_seconds=3.5,
        frames=84,
        camera_move="slow_zoom_in",
        camera_easing="ease_out_expo",
        color_grade="obsidian_gold",
        compact_for_ass=True,
        visual_payload={"title": "Hook", "narration": "Hello"},
    )
    assert cache.put(
        "scene_clips",
        key,
        src_mp4,
        primary_ext=".mp4",
        src_companion=src_png,
        companion_ext=".png",
        metadata={"scene_id": "s1"},
    )

    dst_mp4 = tmp_path / "out" / "scene.mp4"
    dst_png = tmp_path / "out" / "plate.png"
    hit = cache.get(
        "scene_clips",
        key,
        dst_mp4,
        primary_ext=".mp4",
        dest_companion=dst_png,
        companion_ext=".png",
    )
    assert hit == {"scene_id": "s1"}
    assert dst_mp4.read_bytes() == b"fake-mp4-bytes-0001"
    assert dst_png.read_bytes() == b"fake-png-bytes-0001"

    # Tampering with cached primary file must fail SHA-256 verification and degrade cleanly to miss
    cached_primary = tmp_path / "cache" / "scene_clips" / key[:2] / f"{key}.mp4"
    cached_primary.write_bytes(b"corrupted-bytes")
    miss = cache.get("scene_clips", key, tmp_path / "out2" / "scene.mp4", primary_ext=".mp4")
    assert miss is None


def test_content_hash_cache_lru_eviction(tmp_path: Path) -> None:
    cache = ContentHashVideoCache(tmp_path / "cache", enabled=True, max_bytes=10 * 1024 * 1024, max_entries=8)
    for i in range(16):
        f = tmp_path / f"item_{i}.wav"
        f.write_bytes(f"audio-{i:03d}".encode("utf-8"))
        k = build_tts_segment_cache_key(
            engine="piper",
            model_fingerprint="m1",
            language="zh-cn",
            text=f"segment {i}",
        )
        assert cache.put("tts_segments", k, f, primary_ext=".wav")
        time.sleep(0.005)
    remaining = list((tmp_path / "cache").rglob("*.meta.json"))
    assert len(remaining) <= 8


def test_content_hash_cache_disabled_mode(tmp_path: Path) -> None:
    cache = ContentHashVideoCache(tmp_path / "cache", enabled=False)
    src = tmp_path / "a.m4a"
    src.write_bytes(b"audio")
    k = build_audio_mix_cache_key(
        narration_wav_sha256="a" * 64,
        srt_sha256="b" * 64,
        bgm_source_kind="ambient",
        bgm_fingerprint="none",
        bgm_duration=10.0,
    )
    assert cache.put("audio_mix", k, src, primary_ext=".m4a") is False
    assert cache.get("audio_mix", k, tmp_path / "b.m4a", primary_ext=".m4a") is None


def test_piper_parallel_synthesis_and_segment_cache(tmp_path: Path) -> None:
    from muse import one_click_video as ocv

    cache = ContentHashVideoCache(tmp_path / "cache", enabled=True)
    fake_exe = tmp_path / "piper.exe"
    fake_model = tmp_path / "zh.onnx"
    fake_exe.write_bytes(b"exe")
    fake_model.write_bytes(b"model")

    calls: list[str] = []

    def fake_synth(text: str, model_path: Path, out_wav: Path, *, executable: Path) -> Path:
        calls.append(text)
        _write_test_wav(out_wav, duration_s=0.6, freq_hz=440.0 + len(text) * 10)
        return out_wav

    payload = [
        {"text": "第一句旁白", "pause_after_ms": 200},
        {"text": "第二句旁白", "pause_after_ms": 200},
        {"text": "第三句旁白", "pause_after_ms": 200},
    ]

    with mock.patch("muse.piper_tts.synthesize_with_cli", side_effect=fake_synth):
        out1 = tmp_path / "run1.wav"
        res1 = ocv._synthesize_mandarin_segments_with_piper(
            payload, out1, executable=fake_exe, model_path=fake_model, cache=cache, max_workers=3,
        )
        assert res1["cache_stats"]["hits"] == 0
        assert res1["cache_stats"]["misses"] == 3
        assert len(calls) == 3
        assert len(res1["segments"]) == 3

        # Second run with identical payload must hit 3/3 cached segments with zero CLI calls
        out2 = tmp_path / "run2.wav"
        res2 = ocv._synthesize_mandarin_segments_with_piper(
            payload, out2, executable=fake_exe, model_path=fake_model, cache=cache, max_workers=3,
        )
        assert res2["cache_stats"]["hits"] == 3
        assert res2["cache_stats"]["misses"] == 0
        assert len(calls) == 3
        assert out1.read_bytes() == out2.read_bytes()

        # Partial edit (only segment 2 changed): 2 hits + 1 miss
        payload_mod = [
            {"text": "第一句旁白", "pause_after_ms": 200},
            {"text": "第二句已修改旁白", "pause_after_ms": 200},
            {"text": "第三句旁白", "pause_after_ms": 200},
        ]
        out3 = tmp_path / "run3.wav"
        res3 = ocv._synthesize_mandarin_segments_with_piper(
            payload_mod, out3, executable=fake_exe, model_path=fake_model, cache=cache, max_workers=3,
        )
        assert res3["cache_stats"]["hits"] == 2
        assert res3["cache_stats"]["misses"] == 1
        assert len(calls) == 4
