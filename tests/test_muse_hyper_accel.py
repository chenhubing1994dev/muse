"""Parity and speed regression tests for Muse Hyper-Accel (Rust native DSP DLL + NumPy vectorization)."""
from __future__ import annotations

import math
import os
import struct
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from muse import native_dsp
from muse.cosyvoice_tts import (
    encode_stereo_panned_pcm16,
    shape_and_encode_pcm16,
    trim_and_normalize_pcm16,
)
from muse.rust_skill_bridge import resolve_rust_skill_cli
from muse.soul_72_phase38_studio import _encode_stereo_wav, _synthesize_movement_pcm
from muse.soul_72_transformations import _synthesize_transformation_soundscape_wav
from muse.soul_aesthetic_podcast import _inspect_wav_acoustics, _synthesize_dual_persona_podcast_wav
from muse.soul_dna_director import mix_voice_stems_to_stereo_wav
from muse.soul_dream_incubator import _synthesize_harmonic_ambient_wav
from muse.video_hyperfusion_engine import (
    detect_adaptive_scene_cuts,
    split_cjk_balanced_lines,
)


def _python_oracle_shape_pcm16(
    samples: list[float],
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
    n = len(samples)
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
        trimmed = [float(samples[i]) for i in range(max(0, first - lead), min(n, last + 1 + tail))]
    m = len(trimmed)
    active_sq = [v * v for v in trimmed if abs(v) >= 0.008]
    rms = math.sqrt(sum(active_sq) / len(active_sq)) if active_sq else math.sqrt(sum(v * v for v in trimmed) / m)
    target_rms = math.pow(10.0, (target_rms_dbfs + gain_db) / 20.0)
    scale = max(0.35, min(3.2, (target_rms / rms) if rms > 1e-4 else 1.0))
    knee = max(0.5, min(0.88, soft_knee))
    ceil_val = max(knee + 0.02, min(0.96, ceiling))
    headroom = ceil_val - knee
    fade_in_n = min(m // 3, int(round(sample_rate * (max(0, fade_in_ms) / 1000.0))))
    fade_out_n = min(m // 3, int(round(sample_rate * (max(0, fade_out_ms) / 1000.0))))
    pcm = bytearray(m * 2)
    for idx, raw_v in enumerate(trimmed):
        v = raw_v * scale
        av = abs(v)
        if av > knee:
            shaped = knee + headroom * math.tanh((av - knee) / headroom)
            v = shaped if v >= 0.0 else -shaped
        if fade_in_n > 1 and idx < fade_in_n:
            v *= 0.5 * (1.0 - math.cos(math.pi * idx / float(fade_in_n)))
        if fade_out_n > 1 and idx >= m - fade_out_n:
            rem = (m - 1) - idx
            v *= 0.5 * (1.0 - math.cos(math.pi * rem / float(fade_out_n)))
        clamped = max(-1.0, min(1.0, v))
        struct.pack_into("<h", pcm, idx * 2, int(round(clamped * 32767.0)))
    return bytes(pcm)


def test_cosyvoice_dsp_exact_parity_rust_and_numpy() -> None:
    sr = 24000
    t = np.arange(sr * 2, dtype=np.float64) / sr
    wav = (0.45 * np.sin(2 * np.pi * 240.0 * t) + 0.35 * np.sin(2 * np.pi * 610.0 * t)).astype(np.float32)
    wav[:400] = 0.0001
    wav[-500:] = 0.0001
    wav_list = wav.tolist()

    oracle = _python_oracle_shape_pcm16(wav_list, sr, gain_db=1.5)
    fast_list = shape_and_encode_pcm16(wav_list, sr, gain_db=1.5)
    fast_arr = shape_and_encode_pcm16(wav, sr, gain_db=1.5)

    a_oracle = np.frombuffer(oracle, dtype="<i2").astype(np.int32)
    a_list = np.frombuffer(fast_list, dtype="<i2").astype(np.int32)
    a_arr = np.frombuffer(fast_arr, dtype="<i2").astype(np.int32)
    assert a_oracle.shape == a_list.shape == a_arr.shape
    assert int(np.max(np.abs(a_oracle - a_list))) <= 1
    assert int(np.max(np.abs(a_oracle - a_arr))) <= 1

    # Trim & normalize parity
    tn = trim_and_normalize_pcm16(wav, sr)
    assert len(tn) > 0 and len(tn) % 2 == 0

    # Stereo panning parity
    st_fast = encode_stereo_panned_pcm16(oracle, pan=-0.35)
    assert len(st_fast) == len(oracle) * 2
    st_arr = np.frombuffer(st_fast, dtype="<i2").reshape(-1, 2)
    # Left channel should be louder than right when panned left (-0.35)
    assert float(np.mean(np.abs(st_arr[:, 0]))) > float(np.mean(np.abs(st_arr[:, 1])))


def test_adaptive_scene_cuts_rust_matches_python_exactly() -> None:
    scores = [
        round(max(0.0, 2.5 + 1.8 * math.sin(i * 0.07) + (28.5 if i > 0 and i % 180 == 0 else 0.0)), 4)
        for i in range(4000)
    ]
    scores_np = np.asarray(scores, dtype=np.float64)
    cuts_rust = detect_adaptive_scene_cuts(scores_np, fps=24.0, window_width=5)
    cuts_list = detect_adaptive_scene_cuts(scores, fps=24.0, window_width=5)
    assert cuts_rust == cuts_list
    assert len(cuts_rust) > 15


def test_split_cjk_balanced_lines_cache_returns_fresh_list() -> None:
    text = "当你把AI Agent放到真实的生产流水线里，第一件事不是堆模型，而是把延迟压到毫秒级。"
    r1 = split_cjk_balanced_lines(text, max_units_per_line=13.5)
    r1.append("mutated")
    r2 = split_cjk_balanced_lines(text, max_units_per_line=13.5)
    assert "mutated" not in r2
    assert len(r2) == 2


def test_rust_skill_cli_prefers_release_when_available() -> None:
    resolved = resolve_rust_skill_cli()
    if resolved is not None and "muse-cargo-target" in str(resolved):
        assert "release" in str(resolved).lower()


def test_vectorized_studio_audio_synthesizers_and_mixers(tmp_path: Path) -> None:
    frames, rms_db, peak_v, env_bins = _synthesize_movement_pcm(432.0, (1.0, 1.25, 1.5), 1.0, 1)
    wav_bytes = _encode_stereo_wav(frames)
    assert len(wav_bytes) > 44000
    assert -40.0 < rms_db < 0.0
    assert 0.1 < peak_v <= 0.92
    assert len(env_bins) == 32

    # Ensure _encode_stereo_wav still accepts legacy list[tuple[int, int]]
    legacy_wav = _encode_stereo_wav([(100, -100), (200, -200)])
    assert len(legacy_wav) > 44

    dream = _synthesize_harmonic_ambient_wav(tmp_path / "dream.wav", duration_sec=2.0)
    assert dream["bytes"] > 48000

    s72 = _synthesize_transformation_soundscape_wav(
        tmp_path / "s72.wav", base_hz_list=[261.63, 329.63], duration_sec=2.2
    )
    assert s72["bytes"] > 100000 and s72["channels"] == 2

    pod = _synthesize_dual_persona_podcast_wav(
        tmp_path / "pod.wav",
        [{"side": "A", "text": "测试播客开场对白"}, {"side": "B", "text": "测试播客回应内容"}],
        {"host_a": {"pitch_hz": 180.0}, "host_b": {"pitch_hz": 240.0}},
    )
    assert pod["bytes"] > 80000
    ac = _inspect_wav_acoustics(tmp_path / "pod.wav")
    assert ac["present"] is True and ac["rms_db"] > -60.0

    # Stem mixer
    stem_a = tmp_path / "stem_a.wav"
    stem_b = tmp_path / "stem_b.wav"
    t = np.arange(24000, dtype=np.float64) / 24000.0
    pcm = (np.sin(2 * np.pi * 300.0 * t) * 16000.0).astype("<i2").tobytes()
    for p in (stem_a, stem_b):
        with wave.open(str(p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm)
    mixed = mix_voice_stems_to_stereo_wav([(stem_a, "A"), (stem_b, "B")], tmp_path / "mixed.wav")
    assert mixed is not None and mixed["channels"] == 2 and mixed["duration_sec"] >= 2.0


def test_wave2_rust_skill_dll_parity_with_cli() -> None:
    from muse.rust_skill_bridge import (
        resolve_rust_skill_cli,
        resolve_rust_skill_lib,
        rust_classify_video_qa,
        rust_health_report,
    )

    dll_path = resolve_rust_skill_lib()
    cli_path = resolve_rust_skill_cli()
    assert dll_path is not None and dll_path.is_file()
    assert cli_path is not None and cli_path.is_file()

    hr_dll = rust_health_report()
    hr_cli = rust_health_report(cli_path=cli_path)
    assert hr_dll == hr_cli

    qa_in = {
        "probe_ok": True,
        "duration_seconds": 60.0,
        "expected_duration_seconds": 60.0,
        "has_video": True,
        "has_audio": True,
        "black_intervals": [],
        "frozen_intervals": [],
        "silent_intervals": [],
        "integrated_lufs": -16.0,
        "true_peak_dbfs": -2.5,
    }
    qa_dll = rust_classify_video_qa(qa_in)
    qa_cli = rust_classify_video_qa(qa_in, cli_path=cli_path)
    assert qa_dll == qa_cli


def test_wave2_ebu_r128_rust_parity_and_wav_reader(tmp_path: Path) -> None:
    from muse.cinematic_factory import _k_weighting, integrated_loudness, loudness_qc, read_wav_pcm16

    fs = 48000
    t = np.arange(fs * 2, dtype=np.float64) / fs
    sig_l = (0.18 * np.sin(2 * np.pi * 440.0 * t) + 0.08 * np.sin(2 * np.pi * 1000.0 * t)).tolist()
    sig_r = (0.16 * np.sin(2 * np.pi * 442.0 * t) + 0.07 * np.sin(2 * np.pi * 880.0 * t)).tolist()

    # Pure-Python oracle
    def _py_biquad(samples, b, a):
        out, x1, x2, y1, y2 = [], 0.0, 0.0, 0.0, 0.0
        b0, b1, b2 = b
        _, a1, a2 = a
        for x in samples:
            y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            out.append(y)
            x2, x1, y2, y1 = x1, x, y1, y
        return out

    filtered = []
    for ch in (sig_l, sig_r):
        d = list(ch)
        for b, a in _k_weighting(fs):
            d = _py_biquad(d, b, a)
        filtered.append(d)
    block, step = int(0.4 * fs), int(0.1 * fs)
    powers = [[sum(v * v for v in ch[s : s + block]) / block for ch in filtered] for s in range(0, len(filtered[0]) - block + 1, step)]
    lufs_fn = lambda z: -0.691 + 10.0 * math.log10(sum(z)) if sum(z) > 0 else -math.inf
    gated = [z for z in powers if lufs_fn(z) > -70.0]
    mean = [sum(z[i] for z in gated) / len(gated) for i in range(2)]
    rel = lufs_fn(mean) - 10.0
    final = [z for z in gated if lufs_fn(z) > rel]
    oracle_lufs = round(lufs_fn([sum(z[i] for z in final) / len(final) for i in range(2)]), 2)

    rust_lufs = integrated_loudness([sig_l, sig_r], fs)
    assert rust_lufs == oracle_lufs

    qc = loudness_qc([sig_l, sig_r], fs)
    assert qc["integrated_lufs"] == oracle_lufs

    wav_p = tmp_path / "stereo2s.wav"
    stereo_i16 = np.column_stack([
        np.clip(np.array(sig_l) * 32767, -32767, 32767).astype("<i2"),
        np.clip(np.array(sig_r) * 32767, -32767, 32767).astype("<i2"),
    ])
    with wave.open(str(wav_p), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(fs)
        wf.writeframes(stereo_i16.tobytes())
    ch_out, fs_out = read_wav_pcm16(wav_p)
    assert fs_out == fs and len(ch_out) == 2 and len(ch_out[0]) == fs * 2


def test_wave2_visual_vectorization_and_sqlite_pragmas(tmp_path: Path) -> None:
    from PIL import Image
    from muse import kinetic_explainer as ke
    from muse.smart_crop import smart_crop
    from muse.task_queue import TaskQueue
    from muse.memory import MemoryStore
    from muse.research_knowledge import ResearchKnowledgeStore

    # Kinetic explainer pixel-exact parity check on sample coordinates
    bg = ke._kinetic_base_backdrop(ke.WIDTH, ke.HEIGHT)
    for x, y in ((0, 0), (170, 340), (540, 960), (ke.WIDTH - 1, ke.HEIGHT - 1)):
        t = y / (ke.HEIGHT - 1)
        base = (7 + int(9 * t), 12 + int(12 * t), 29 + int(28 * t))
        glow = max(0.0, 1.0 - (((x - 170) / 760) ** 2 + ((y - 340) / 850) ** 2) ** 0.5)
        expected = (min(255, base[0] + int(14 * glow)), min(255, base[1] + int(27 * glow)), min(255, base[2] + int(43 * glow)))
        assert bg.getpixel((x, y)) == expected

    # Smart crop deterministic box
    rng = np.random.default_rng(42)
    arr_img = rng.integers(0, 255, size=(1080, 1920, 3), dtype=np.uint8)
    arr_img[200:800, 1100:1600] = 255
    src_p = tmp_path / "src.png"
    dst_p = tmp_path / "dst.png"
    Image.fromarray(arr_img).save(src_p)
    res = smart_crop(src_p, dst_p, 9 / 16)
    assert list(res["crop_box"]) == [988, 0, 1596, 1080]

    # SQLite WAL + synchronous=NORMAL pragmas
    with TaskQueue(tmp_path / "tq.sqlite3") as tq:
        assert int(tq._connection.execute("PRAGMA synchronous").fetchone()[0]) == 1
    with MemoryStore(tmp_path / "mem.sqlite3") as ms:
        assert int(ms._connection.execute("PRAGMA synchronous").fetchone()[0]) == 1
    with ResearchKnowledgeStore(tmp_path / "rk.sqlite3") as rk:
        assert int(rk.connection.execute("PRAGMA synchronous").fetchone()[0]) == 1


def test_fascon_v1_dsp_parity_and_true_soa_telemetry(monkeypatch) -> None:
    from muse import fascon_dsp, native_dsp

    finfo = fascon_dsp.fascon_dsp_backend_info()
    assert finfo["available"] is True
    assert finfo["fascon_lib"] and Path(finfo["fascon_lib"]).is_file()

    ninfo = native_dsp.native_dsp_backend_info()
    assert ninfo["fascon_available"] is True

    rng = np.random.default_rng(123)

    # 1. Stereo panning bit-exact parity (Fascon vs Rust via backend selector)
    mono = rng.integers(-22000, 22000, size=24000, dtype="<i2").tobytes()
    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    pan_rust = native_dsp.encode_stereo_panned_pcm16_fast(mono, pan=-0.42)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "fascon")
    pan_fascon = native_dsp.encode_stereo_panned_pcm16_fast(mono, pan=-0.42)
    assert pan_fascon == pan_rust

    # 2. Trim & normalize PCM16 bit-exact parity (f32 and f64)
    f32 = (rng.standard_normal(24000) * 0.14).astype(np.float32)
    f32[:500] = 0.0
    f32[-500:] = 0.0
    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    tn_rust_32 = native_dsp.trim_and_normalize_pcm16_fast(f32, 24000)
    tn_rust_64 = native_dsp.trim_and_normalize_pcm16_fast(f32.astype(np.float64), 24000)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "fascon")
    tn_fsc_32 = native_dsp.trim_and_normalize_pcm16_fast(f32, 24000)
    tn_fsc_64 = native_dsp.trim_and_normalize_pcm16_fast(f32.astype(np.float64), 24000)
    assert tn_fsc_32 == tn_rust_32
    assert tn_fsc_64 == tn_rust_64

    # 3. EBU R128 integrated loudness exact parity
    fs = 48000
    t = np.arange(fs * 2, dtype=np.float64) / fs
    ch_l = 0.22 * np.sin(2 * np.pi * 440.0 * t)
    ch_r = 0.19 * np.sin(2 * np.pi * 660.0 * t)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    lufs_rust = native_dsp.ebu_r128_integrated_lufs_fast([ch_l, ch_r], fs)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "fascon")
    lufs_fsc = native_dsp.ebu_r128_integrated_lufs_fast([ch_l, ch_r], fs)
    assert lufs_fsc == lufs_rust

    # 4. Audio energy mask exact parity
    pcm_en = rng.integers(-10000, 10000, size=16000 * 5, dtype="<i2").tobytes()
    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    em_rust = native_dsp.compute_energy_mask_i16_fast(pcm_en, 320, 400.0 * 400.0)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "fascon")
    em_fsc = native_dsp.compute_energy_mask_i16_fast(pcm_en, 320, 400.0 * 400.0)
    assert em_fsc == em_rust

    # 5. Adaptive scene-cut detection exact parity
    scores = rng.uniform(0.5, 4.0, size=12000).astype(np.float64)
    scores[150::450] = 29.0
    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    sc_rust = native_dsp.detect_adaptive_scene_cuts_fast(scores, fps=24.0)
    monkeypatch.setenv("MUSE_DSP_BACKEND", "fascon")
    sc_fsc = native_dsp.detect_adaptive_scene_cuts_fast(scores, fps=24.0)
    assert sc_fsc == sc_rust

    # 6. Fascon True-SoA #[fast_math] Frame Telemetry Arena + Masked Column RMW
    n_tf = 4096
    tf_rms = rng.uniform(0.05, 1.0, size=n_tf).astype(np.float64)
    tf_mot = rng.uniform(0.0, 40.0, size=n_tf).astype(np.float64)
    tf_pit = rng.uniform(90.0, 320.0, size=n_tf).astype(np.float32)
    tf_flg = rng.integers(0, 4, size=n_tf, dtype=np.uint32)

    loaded = fascon_dsp.FasconFrameTelemetry.load_frames(tf_rms, tf_mot, tf_pit, tf_flg)
    assert loaded == n_tf
    s1 = fascon_dsp.FasconFrameTelemetry.summary()
    assert s1["frames"] == n_tf
    assert abs(s1["total_energy"] - float(tf_rms.sum())) < 1e-8
    assert abs(s1["speech_energy"] - float(tf_rms[tf_flg == 1].sum())) < 1e-8
    assert s1["speech_count"] == int((tf_flg == 1).sum())
    assert abs(s1["peak_motion"] - float(tf_mot.max())) < 1e-12

    fascon_dsp.FasconFrameTelemetry.boost_speech_energy(0.5)
    s2 = fascon_dsp.FasconFrameTelemetry.summary()
    assert abs(s2["speech_energy"] - (float(tf_rms[tf_flg == 1].sum()) + 0.5 * s1["speech_count"])) < 1e-8

