"""Targeted tests for Muse TTS naturalness upgrades (CosyVoice3, Piper prosody, cinema voice polish)."""
from __future__ import annotations

import json
import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from muse.cosyvoice_tts import (
    COSYVOICE_ENGINE_ID,
    resolve_cosyvoice_instruct,
    resolve_cosyvoice_paths,
    shape_and_encode_pcm16,
    synthesize_segments_with_cosyvoice3,
    trim_and_normalize_pcm16,
)
from muse.one_click_video_audio import produce_mixed_audio_track
from muse.piper_tts import synthesize_with_cli
from muse.video_compose_quality import build_hybrid_ducking_audio_filter
from muse.voice_emotion_director import (
    classify_beat_intent,
    direct_narration_script,
    has_cosyvoice_control_tokens,
    split_into_expressive_beats,
    strip_expressive_markup,
)


def _write_pcm16_wav(path: Path, sample_rate: int = 24000, duration_seconds: float = 0.25) -> None:
    n_frames = int(round(sample_rate * duration_seconds))
    buf = bytearray(n_frames * 2)
    for i in range(n_frames):
        val = int(round(12000 * math.sin(2.0 * math.pi * 260.0 * i / sample_rate)))
        struct.pack_into("<h", buf, i * 2, val)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))


def test_piper_cli_supports_optional_prosody_flags_and_preserves_default_argv(tmp_path: Path) -> None:
    model = tmp_path / "voice.onnx"
    cfg = tmp_path / "voice.onnx.json"
    out_default = tmp_path / "default.wav"
    out_prosody = tmp_path / "prosody.wav"
    model.write_bytes(b"onnx")
    cfg.write_text("{}", encoding="utf-8")

    captured: list[list[str]] = []

    def fake_runner(command, **kwargs):
        captured.append(list(command))
        out_path = Path(command[command.index("-f") + 1])
        _write_pcm16_wav(out_path, sample_rate=22050, duration_seconds=0.1)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    synthesize_with_cli("测试默认参数", model, out_default, executable="piper", runner=fake_runner)
    synthesize_with_cli(
        "测试自然韵律参数",
        model,
        out_prosody,
        executable="piper",
        length_scale=0.96,
        noise_scale=0.72,
        noise_w_scale=0.85,
        sentence_silence=0.22,
        runner=fake_runner,
    )

    assert "--length-scale" not in captured[0]
    assert "--length-scale" in captured[1]
    assert "0.960" in captured[1]
    assert "--noise-scale" in captured[1]
    assert "0.720" in captured[1]
    assert "--noise-w-scale" in captured[1]
    assert "0.850" in captured[1]
    assert "--sentence-silence" in captured[1]
    assert "0.220" in captured[1]


def test_cosyvoice_instruct_and_pcm_trim_normalize() -> None:
    zh_hook = resolve_cosyvoice_instruct(language="zh-CN", role="hook")
    hk_cta = resolve_cosyvoice_instruct(language="zh-HK", role="cta")
    custom = resolve_cosyvoice_instruct(language="zh-CN", custom_instruct="You are a helpful assistant. 轻声细语")

    assert zh_hook.endswith("<|endofprompt|>")
    assert hk_cta.endswith("<|endofprompt|>")
    assert "粤语" in hk_cta
    assert custom.endswith("<|endofprompt|>")

    sr = 24000
    samples = [0.0] * 4800 + [0.2 * math.sin(2.0 * math.pi * 220.0 * i / sr) for i in range(2400)] + [0.0] * 4800
    pcm = trim_and_normalize_pcm16(samples, sr)
    # Trimmed from 12000 samples (0.5s) down to ~4560 samples (~0.19s) and peak normalized near 0.85
    assert 2400 * 2 <= len(pcm) < 6000 * 2
    vals = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    peak = max(abs(v) for v in vals) / 32767.0
    assert 0.80 <= peak <= 0.88


def test_cosyvoice_warm_batch_synthesis_with_mock_worker(tmp_path: Path) -> None:
    cosy_root = tmp_path / "tts-engines" / "CosyVoice"
    model_dir = cosy_root / "pretrained_models" / "Fun-CosyVoice3-0.5B"
    pkg_dir = tmp_path / "tts-engines" / "cosy-venv" / "Lib" / "site-packages"
    prompt_wav = cosy_root / "asset" / "zero_shot_prompt.wav"
    model_dir.mkdir(parents=True)
    pkg_dir.mkdir(parents=True)
    prompt_wav.parent.mkdir(parents=True)
    (model_dir / "cosyvoice3.yaml").write_text("sample_rate: 24000\n", encoding="utf-8")
    _write_pcm16_wav(prompt_wav, sample_rate=24000, duration_seconds=0.1)

    resolved = resolve_cosyvoice_paths(tmp_path)
    assert resolved["ready"] is True

    def fake_runner(cmd, **kwargs):
        cfg = json.loads(Path(cmd[2]).read_text(encoding="utf-8"))
        for job in cfg["jobs"]:
            _write_pcm16_wav(Path(job["output_wav"]), sample_rate=24000, duration_seconds=0.2)
        Path(cfg["report_path"]).write_text(
            json.dumps({"status": "completed", "sample_rate": 24000, "load_seconds": 1.2, "jobs": []}),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    out_wav = tmp_path / "out" / "narration.wav"
    res = synthesize_segments_with_cosyvoice3(
        [
            {"text": "第一幕测试。", "pause_after_ms": 200, "role": "hook"},
            {"text": "第二幕测试。", "pause_after_ms": 100, "role": "cta"},
        ],
        out_wav,
        workspace=tmp_path,
        language="zh-CN",
        runner=fake_runner,
    )
    assert res["engine"] == COSYVOICE_ENGINE_ID
    assert res["sample_rate"] == 24000
    assert len(res["segments"]) == 2
    assert out_wav.is_file() and out_wav.stat().st_size > 44


def test_cinema_voice_polish_enabled_in_audio_mastering(tmp_path: Path) -> None:
    af = build_hybrid_ducking_audio_filter(
        bgm_tone_filter="highpass=f=80,lowpass=f=6000,",
        bgm_vol_expr="0.08",
        enable_sidechain=True,
        cinema_voice_polish=True,
    )
    assert "equalizer=f=180:t=q:w=1.1:g=1.2" in af
    assert "equalizer=f=2800:t=q:w=1.8:g=-1.2" in af
    assert "equalizer=f=6600:t=q:w=2.0:g=-1.6" in af

    seen_polish: list[bool] = []
    seen_energy: list[bool] = []

    class DummyCache:
        def get(self, *args, **kwargs):
            return None

        def put(self, *args, **kwargs):
            return None

    def spy_filter(**kwargs):
        seen_polish.append(bool(kwargs.get("cinema_voice_polish")))
        seen_energy.append(bool(kwargs.get("expressive_energy")))
        return "anull[out]"

    mixed = tmp_path / "mixed.m4a"
    narration = tmp_path / "narration.wav"
    _write_pcm16_wav(narration)

    def fake_ffmpeg(cmd):
        mixed.write_bytes(b"m4a-ok")
        return SimpleNamespace(returncode=0, stderr="")

    res = produce_mixed_audio_track(
        audio_threads=2,
        video_cache=DummyCache(),
        audio_cache_key="k1",
        mixed_audio=mixed,
        srt_file=tmp_path / "missing.srt",
        segments=[{"start_seconds": 0.0, "end_seconds": 1.0}],
        bgm_duration=2.0,
        bgm_file=None,
        narration_wav=narration,
        ffmpeg_executable="ffmpeg",
        run_ffmpeg_fn=fake_ffmpeg,
        build_ambient_bgm_lavfi_fn=lambda d: "aevalsrc=0:d=2",
        build_hybrid_ducking_audio_filter_fn=spy_filter,
    )
    assert res["sidechain_active"] is True
    assert seen_polish == [True]
    assert seen_energy == [True]


def test_expressive_voice_director_beats_tokens_and_dynamic_arc() -> None:
    beats = split_into_expressive_beats(
        "你有没有发现，很多人明明很努力却越活越累？其实真正消耗你的，从来不是忙碌本身！记住这一刻，把能量收回来。",
        max_beats=3,
    )
    assert len(beats) == 3
    assert classify_beat_intent(beats[0], role="hook", beat_index=0, beat_count=3) == "rhetorical_hook"
    assert classify_beat_intent(beats[1], role="insight", beat_index=1, beat_count=3) == "climax_punch"

    plan = direct_narration_script(
        [
            {"text": "深夜静下来的时候，你有没有问过自己，为什么越努力越迷茫？", "role": "hook", "pause_after_ms": 240},
            {"text": "其实真正的答案从来不在外界，而在你此刻的选择！", "role": "insight", "pause_after_ms": 240},
            {"text": "从今天开始，把热情点亮，让每一次出发都带着光。", "role": "cta", "pause_after_ms": 240},
        ],
        language="zh-CN",
        energy_profile="passionate_storyteller",
    )
    assert plan["scene_count"] == 3
    assert plan["beat_count"] >= 3
    assert plan["control_token_beats"] >= 2
    assert plan["speed_range"][0] < plan["speed_range"][1]
    assert plan["gain_db_range"][0] < plan["gain_db_range"][1]
    for beat in plan["beats"]:
        assert beat["instruct"].endswith("<|endofprompt|>")
        assert not has_cosyvoice_control_tokens(strip_expressive_markup(beat["spoken_text"]))


def test_cosyvoice_v2_persona_rms_crescendo_and_text_frontend_routing(tmp_path: Path) -> None:
    cosy_root = tmp_path / "tts-engines" / "CosyVoice"
    model_dir = cosy_root / "pretrained_models" / "Fun-CosyVoice3-0.5B"
    pkg_dir = tmp_path / "tts-engines" / "cosy-venv" / "Lib" / "site-packages"
    allure_wav = cosy_root / "voice-samples" / "04_confident_allure.wav"
    fallback_wav = cosy_root / "asset" / "zero_shot_prompt.wav"
    model_dir.mkdir(parents=True)
    pkg_dir.mkdir(parents=True)
    allure_wav.parent.mkdir(parents=True)
    fallback_wav.parent.mkdir(parents=True)
    (model_dir / "cosyvoice3.yaml").write_text("sample_rate: 24000\n", encoding="utf-8")
    _write_pcm16_wav(allure_wav, sample_rate=24000, duration_seconds=0.1)
    _write_pcm16_wav(fallback_wav, sample_rate=24000, duration_seconds=0.1)

    resolved = resolve_cosyvoice_paths(tmp_path)
    assert resolved["voice_persona"] == "energetic_host"
    assert resolved["prompt_wav"] == allure_wav.resolve()

    # Verify RMS-anchored dynamic crescendo contrast + zero clipping
    sr = 24000
    tone = [0.15 * math.sin(2.0 * math.pi * 240.0 * i / sr) for i in range(4800)]
    pcm_intimate = shape_and_encode_pcm16(tone, sr, gain_db=-0.9)
    pcm_climax = shape_and_encode_pcm16(tone, sr, gain_db=1.6)
    vals_i = struct.unpack(f"<{len(pcm_intimate) // 2}h", pcm_intimate)
    vals_c = struct.unpack(f"<{len(pcm_climax) // 2}h", pcm_climax)
    rms_i = math.sqrt(sum(v * v for v in vals_i) / len(vals_i))
    rms_c = math.sqrt(sum(v * v for v in vals_c) / len(vals_c))
    assert rms_c > rms_i * 1.25
    assert max(abs(v) for v in vals_c) / 32767.0 <= 0.91

    captured_cfg: dict = {}

    def fake_runner(cmd, **kwargs):
        cfg = json.loads(Path(cmd[2]).read_text(encoding="utf-8"))
        captured_cfg.update(cfg)
        for job in cfg["jobs"]:
            _write_pcm16_wav(Path(job["output_wav"]), sample_rate=24000, duration_seconds=0.15)
        Path(cfg["report_path"]).write_text(
            json.dumps({"status": "completed", "sample_rate": 24000, "load_seconds": 0.9, "jobs": []}),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    out_wav = tmp_path / "out" / "expressive.wav"
    res = synthesize_segments_with_cosyvoice3(
        [
            {"text": "深夜静下来时，你有没有发现自己其实一直在硬撑？别再消耗自己了！", "role": "hook", "pause_after_ms": 240},
            {"text": "从今天起，把真正的热爱重新点燃！", "role": "cta", "pause_after_ms": 240},
        ],
        out_wav,
        workspace=tmp_path,
        language="zh-CN",
        runner=fake_runner,
    )
    assert len(res["segments"]) == 2
    assert res["expressive_director"]["beat_count"] >= 3
    assert any(job["text_frontend"] is False for job in captured_cfg["jobs"])
    assert len({round(job["speed"], 3) for job in captured_cfg["jobs"]}) >= 2
    assert len({round(job["gain_db"], 2) for job in captured_cfg["jobs"]}) >= 2


def test_expressive_energy_mastering_chain_preserves_breath_and_punch() -> None:
    af = build_hybrid_ducking_audio_filter(
        bgm_tone_filter="highpass=f=80,lowpass=f=6000,",
        bgm_vol_expr="0.08",
        enable_sidechain=True,
        cinema_voice_polish=True,
        expressive_energy=True,
    )
    assert "afftdn=nf=-40" in af
    assert "equalizer=f=135:t=q:w=1.0:g=1.0" in af
    assert "equalizer=f=4600:t=q:w=1.5:g=1.4" in af
    assert "asoftclip=type=tanh:threshold=0.90" in af
    assert "acompressor=threshold=-14dB:ratio=1.5:attack=22:release=140:makeup=1.1" in af
    assert "LRA=15" in af


def test_podcast_dialogue_dual_host_stereo_and_colored_ass(tmp_path: Path) -> None:
    from muse.podcast_dialogue_director import build_podcast_dialogue_scenes
    from muse.video_hyperfusion_engine import build_cinematic_ass_subtitles

    scenes = build_podcast_dialogue_scenes("打破拖延与内耗", language="zh-CN", cast_id="spark_duo")
    assert len(scenes) == 4
    assert [sc["speaker"] for sc in scenes] == ["male", "female", "male", "female"]
    assert scenes[0]["stereo_pan"] < 0 and scenes[1]["stereo_pan"] > 0
    assert scenes[0]["voice_persona"] == "male_host"
    assert scenes[1]["voice_persona"] == "energetic_host"

    # Build mock CosyVoice3 environment with both male + female reference WAVs
    cosy_root = tmp_path / "tts-engines" / "CosyVoice"
    model_dir = cosy_root / "pretrained_models" / "Fun-CosyVoice3-0.5B"
    pkg_dir = tmp_path / "tts-engines" / "cosy-venv" / "Lib" / "site-packages"
    male_wav = cosy_root / "asset" / "cross_lingual_prompt.wav"
    female_wav = cosy_root / "voice-samples" / "04_confident_allure.wav"
    model_dir.mkdir(parents=True)
    pkg_dir.mkdir(parents=True)
    male_wav.parent.mkdir(parents=True)
    female_wav.parent.mkdir(parents=True)
    (model_dir / "cosyvoice3.yaml").write_text("sample_rate: 24000\n", encoding="utf-8")
    _write_pcm16_wav(male_wav, sample_rate=24000, duration_seconds=0.1)
    _write_pcm16_wav(female_wav, sample_rate=24000, duration_seconds=0.1)

    captured_cfg: dict = {}

    def fake_runner(cmd, **kwargs):
        cfg = json.loads(Path(cmd[2]).read_text(encoding="utf-8"))
        captured_cfg.update(cfg)
        for job in cfg["jobs"]:
            _write_pcm16_wav(Path(job["output_wav"]), sample_rate=24000, duration_seconds=0.15)
        Path(cfg["report_path"]).write_text(
            json.dumps({"status": "completed", "sample_rate": 24000, "load_seconds": 0.7, "jobs": []}),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    payload = [
        {
            "text": sc["narration"],
            "role": sc["role"],
            "speaker": sc["speaker"],
            "speaker_name": sc["speaker_name"],
            "speaker_gender": sc["speaker_gender"],
            "voice_persona": sc["voice_persona"],
            "stereo_pan": sc["stereo_pan"],
            "pause_after_ms": sc["pause_after_ms"],
        }
        for sc in scenes[:2]
    ]
    out_wav = tmp_path / "out" / "podcast_stereo.wav"
    res = synthesize_segments_with_cosyvoice3(
        payload,
        out_wav,
        workspace=tmp_path,
        language="zh-CN",
        energy_profile="podcast_banter",
        runner=fake_runner,
    )
    assert res["stereo_soundstage"] is True
    assert res["channels"] == 2
    assert set(res["voice_personas_used"]) == {"male_host", "energetic_host"}
    used_prompts = {Path(j["prompt_wav"]).name for j in captured_cfg["jobs"]}
    assert used_prompts == {"cross_lingual_prompt.wav", "04_confident_allure.wav"}

    # Verify stereo panning actually places male left-leaning and female right-leaning
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    stereo_vals = struct.unpack(f"<{len(raw) // 2}h", raw)
    # First 0.10s belongs to male (-0.18 -> L > R)
    m_end = int(sr * 0.10) * 2
    l_rms_m = math.sqrt(sum(v * v for v in stereo_vals[0:m_end:2]) / max(1, m_end // 2))
    r_rms_m = math.sqrt(sum(v * v for v in stereo_vals[1:m_end:2]) / max(1, m_end // 2))
    assert l_rms_m > r_rms_m * 1.15

    # Verify ASS subtitles emit distinct speaker styles & speaker labels
    ass_text = build_cinematic_ass_subtitles(
        [
            {"text": "先抛一个问题？", "speaker_name": "陈屿", "speaker_color_hex": "#F5B95F", "start_seconds": 0.0, "end_seconds": 2.0},
            {"text": "哈哈太真实了！", "speaker_name": "林晚", "speaker_color_hex": "#FF8DA1", "start_seconds": 2.0, "end_seconds": 4.0},
        ],
        width=1080,
        height=1920,
    )
    assert "Style: MuseSpk1," in ass_text
    assert "Style: MuseSpk2," in ass_text
    assert "陈屿：" in ass_text
    assert "林晚：" in ass_text


def test_cantonese_yujie_and_street_rogue_v4_contrast_profiles() -> None:
    from muse.cosyvoice_tts import VOICE_PERSONAS
    from muse.podcast_dialogue_director import build_podcast_dialogue_scenes

    for persona in ("hk_yujie", "hk_yujie_midnight", "hk_yujie_electric", "hk_rogue_male"):
        assert persona in VOICE_PERSONAS

    turns = [
        {
            "speaker": "male",
            "role": "hook",
            "narration": "喂大佬，黐线㗎你？讲真吖，点解日日扮晒冷静唔肯认攰啫？",
        },
        {
            "speaker": "female",
            "role": "context",
            "narration": "讲白啲，喺外人面前我要保持体面同清醒。但净系对你，我先会偷偷撒娇话好想你揽住我。",
        },
        {
            "speaker": "female",
            "role": "insight",
            "narration": "夜深得返自己嗰阵，都会眼湿湿好委屈。但擦干眼泪，我依然有底气撑起属于自己嘅天！",
        },
    ]
    midnight_scenes = build_podcast_dialogue_scenes(
        "港风深夜御姐与古惑仔对谈",
        turns=turns,
        cast_id="hk_velvet_rogue",
        language="zh-HK",
        energy_profile="midnight_soul",
    )
    electric_scenes = build_podcast_dialogue_scenes(
        "港风高燃反差对谈",
        turns=turns,
        cast_id="hk_electric_duo",
        language="zh-HK",
        energy_profile="electric_hook",
    )
    assert midnight_scenes[0]["voice_persona"] == "hk_rogue_male"
    assert midnight_scenes[1]["voice_persona"] == "hk_yujie_midnight"
    assert electric_scenes[1]["voice_persona"] == "hk_yujie_electric"

    def _to_payload(scs):
        return [
            {
                "text": sc["narration"],
                "role": sc["role"],
                "speaker": sc["speaker"],
                "speaker_name": sc["speaker_name"],
                "speaker_gender": sc["speaker_gender"],
                "voice_persona": sc["voice_persona"],
                "persona_style_hint": sc["persona_style_hint"],
                "stereo_pan": sc["stereo_pan"],
                "pause_after_ms": sc["pause_after_ms"],
                "energy_profile": sc["energy_profile"],
            }
            for sc in scs
        ]

    plan_mid = direct_narration_script(_to_payload(midnight_scenes), language="zh-HK", energy_profile="midnight_soul")
    plan_ele = direct_narration_script(_to_payload(electric_scenes), language="zh-HK", energy_profile="electric_hook")

    intents = set(plan_mid["intent_sequence"])
    assert "street_banter_rogue" in intents
    assert "velvet_tease" in intents
    assert "tender_choke" in intents
    assert "resilient_surge" in intents

    # Wide speed contrast (>= 0.22) and wide gain contrast (>= 4.5 dB)
    assert (plan_mid["speed_range"][1] - plan_mid["speed_range"][0]) >= 0.22
    assert (plan_mid["gain_db_range"][1] - plan_mid["gain_db_range"][0]) >= 4.5
    # Electric hook runs noticeably brisker and hotter than midnight_soul
    assert plan_ele["speed_range"][1] > plan_mid["speed_range"][1]
    assert plan_ele["gain_db_range"][1] > plan_mid["gain_db_range"][1]
    for beat in plan_mid["beats"]:
        assert "请用广东话表达" in beat["instruct"]
        assert beat["instruct"].endswith("<|endofprompt|>")


def test_mandarin_yujie_and_street_rogue_v5_contrast_profiles() -> None:
    from muse.cosyvoice_tts import VOICE_PERSONAS
    from muse.podcast_dialogue_director import build_podcast_dialogue_scenes

    for persona in ("zh_yujie", "zh_yujie_midnight", "zh_yujie_electric", "zh_yujie_sweet", "zh_rogue_male"):
        assert persona in VOICE_PERSONAS

    turns = [
        {
            "speaker": "male",
            "role": "hook",
            "narration": "卧槽大姐头，别装了行不行？天天绷着张冷脸不累得慌吗？",
        },
        {
            "speaker": "female",
            "role": "context",
            "narration": "说白了，在外人面前我当然要保持清醒和体面。但偏偏只对你，我才肯系好安全带偷偷撒娇要你哄呀。",
        },
        {
            "speaker": "female",
            "role": "insight",
            "narration": "夜深剩我一个人时，也会红了眼眶委屈到不行。但擦干眼泪，我照样有底气撑起属于自己的天！",
        },
    ]
    midnight_scenes = build_podcast_dialogue_scenes(
        "普通话深夜御姐与古惑仔对谈",
        turns=turns,
        cast_id="zh_velvet_rogue",
        language="zh-CN",
        energy_profile="midnight_soul",
    )
    electric_scenes = build_podcast_dialogue_scenes(
        "普通话高燃御姐与古惑仔对谈",
        turns=turns,
        cast_id="zh_electric_rogue",
        language="zh-CN",
        energy_profile="electric_hook",
    )
    assert midnight_scenes[0]["voice_persona"] == "zh_rogue_male"
    assert midnight_scenes[1]["voice_persona"] == "zh_yujie_midnight"
    assert electric_scenes[1]["voice_persona"] == "zh_yujie_electric"

    def _to_payload(scs):
        return [
            {
                "text": sc["narration"],
                "role": sc["role"],
                "speaker": sc["speaker"],
                "speaker_name": sc["speaker_name"],
                "speaker_gender": sc["speaker_gender"],
                "voice_persona": sc["voice_persona"],
                "persona_style_hint": sc["persona_style_hint"],
                "stereo_pan": sc["stereo_pan"],
                "pause_after_ms": sc["pause_after_ms"],
                "energy_profile": sc["energy_profile"],
            }
            for sc in scs
        ]

    plan_mid = direct_narration_script(_to_payload(midnight_scenes), language="zh-CN", energy_profile="midnight_soul")
    plan_ele = direct_narration_script(_to_payload(electric_scenes), language="zh-CN", energy_profile="electric_hook")

    intents = set(plan_mid["intent_sequence"])
    assert "street_banter_rogue" in intents
    assert "cool_intellect" in intents
    assert "velvet_tease" in intents
    assert "tender_choke" in intents
    assert "resilient_surge" in intents

    assert (plan_mid["speed_range"][1] - plan_mid["speed_range"][0]) >= 0.22
    assert (plan_mid["gain_db_range"][1] - plan_mid["gain_db_range"][0]) >= 4.5
    assert plan_ele["speed_range"][1] > plan_mid["speed_range"][1]
    assert plan_ele["gain_db_range"][1] > plan_mid["gain_db_range"][1]
    for beat in plan_mid["beats"]:
        assert "请用广东话表达" not in beat["instruct"]
        assert "普通话" in beat["instruct"]
        assert beat["instruct"].endswith("<|endofprompt|>")
