from __future__ import annotations

import json
import math
import struct
import wave
from pathlib import Path

import pytest

from muse.media import discover_media_tools
from muse.one_click_video import run_one_click_video_via_commander
from muse.video_compose_quality import (
    CAMERA_MOVE_PRESETS,
    build_ambient_bgm_lavfi,
    build_eased_progress_expr,
    build_hybrid_ducking_audio_filter,
    build_still_motion_vf,
    build_wan_enhance_vf,
    build_xfade_filter_complex,
    compute_scene_render_durations,
    pick_camera_easing,
    pick_camera_move,
    render_editorial_scene_plate,
    resolve_bgm_source,
)


def _write_tone_wav(path: Path, duration_seconds: float = 1.6, freq: float = 240.0) -> Path:
    rate = 22050
    n_frames = int(rate * duration_seconds)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(n_frames):
            # Mild speech-like amplitude envelope so audio QA sees real dynamic signal
            env = 0.65 + 0.30 * math.sin(2.0 * math.pi * 2.5 * i / rate)
            val = int(12000 * env * math.sin(2.0 * math.pi * freq * i / rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return path


def test_camera_move_rotation_and_override():
    rotated = [pick_camera_move(i) for i in range(1, 5)]
    assert rotated == list(CAMERA_MOVE_PRESETS)
    assert pick_camera_move(1, "pan_left") == "pan_left"
    assert pick_camera_move(2, "unknown_move") == "pan_right"


def test_still_motion_and_wan_enhance_filters():
    for preset in CAMERA_MOVE_PRESETS:
        vf = build_still_motion_vf(1080, 1920, 24, 72, preset)
        assert "zoompan=" in vf
        assert "s=1080x1920:fps=24" in vf
        assert vf.endswith("format=yuv420p")

    wan_vf = build_wan_enhance_vf(1080, 1920, 24)
    assert "unsharp=" in wan_vf
    assert "eq=contrast=" in wan_vf
    assert "fps=24,format=yuv420p" in wan_vf


def test_xfade_duration_alignment_and_filter_complex():
    render_durs, transitions = compute_scene_render_durations([2.0, 2.5, 2.0], transition_seconds=0.35)
    assert len(transitions) == 2
    assert transitions == [0.35, 0.35]
    # First two scenes are padded by 0.35s so xfade overlap preserves total duration 6.5s
    assert render_durs == [2.35, 2.85, 2.0]

    fc, out_pad, total = build_xfade_filter_complex(render_durs, transitions, fps=24)
    assert out_pad == "[vout]"
    assert abs(total - 6.5) < 0.01
    assert "xfade=transition=fade:duration=0.350:offset=2.000" in fc
    assert "fade=t=in:st=0:d=0.200" in fc
    assert "fade=t=out:" in fc


def test_resolve_bgm_source_precedence(tmp_path: Path):
    # 1. No bgm dir -> warm_ambient_pad
    found, kind = resolve_bgm_source(tmp_path)
    assert found is None
    assert kind == "warm_ambient_pad"
    lavfi = build_ambient_bgm_lavfi(6.0)
    assert "aevalsrc=" in lavfi and "0.125*t" in lavfi

    # 2. Workspace data/bgm/ discovered automatically
    bgm_dir = tmp_path / "data" / "bgm"
    bgm_dir.mkdir(parents=True)
    ws_bgm = bgm_dir / "01_lofi.wav"
    ws_bgm.write_bytes(b"RIFF")
    found, kind = resolve_bgm_source(tmp_path)
    assert found == ws_bgm.resolve()
    assert kind == "workspace_bgm"

    # 3. Explicit custom bgm_path overrides workspace
    custom = tmp_path / "custom_bed.mp3"
    custom.write_bytes(b"ID3")
    found, kind = resolve_bgm_source(tmp_path, custom)
    assert found == custom.resolve()
    assert kind == "custom_file"


def test_one_click_video_end_to_end_with_xfade_and_warm_bgm(tmp_path: Path):
    inventory = discover_media_tools()
    if not any(t.tool_id == "ffmpeg" for t in inventory.tools):
        pytest.skip("ffmpeg not installed on host")

    def fake_synthesizer(segment_payload, output_wav: Path, **kwargs):
        out_wav = Path(output_wav)
        segments = []
        cursor = 0.0
        for item in segment_payload:
            dur = 1.8
            segments.append({
                "text": item["text"],
                "start_seconds": round(cursor, 3),
                "end_seconds": round(cursor + dur, 3),
                "duration_seconds": dur,
            })
            cursor += dur

        _write_tone_wav(out_wav, duration_seconds=cursor, freq=260.0)
        return {
            "narration_wav": str(out_wav),
            "segments": segments,
            "total_duration_seconds": round(cursor, 3),
            "engine": "stub_test_tts",
            "model_repo": "test/stub",
            "model_revision": "test",
            "license": "MIT",
        }

    result = run_one_click_video_via_commander(
        tmp_path,
        topic="测试平滑转场与多变运镜成片",
        platform="douyin",
        language="zh-CN",
        commander_root=tmp_path / "commander",
        products_dir=tmp_path / "products",
        narration_synthesizer=fake_synthesizer,
        shot_source="pil",
    )
    assert result["ok"] is True, result
    assert result["qa"]["passed"] is True
    compose_state = json.loads(
        (tmp_path / "data" / "one_click_video" / result["plan_id"] / "compose_video.json").read_text(encoding="utf-8")
    )
    assert compose_state["transition_mode"] == "xfade"
    assert compose_state["bgm_source"] == "warm_ambient_pad"
    assert compose_state["camera_moves"] == ["slow_zoom_in", "pan_right", "slow_zoom_out"]
    assert compose_state["camera_easings"] == ["ease_out_expo", "ease_in_out_sine", "ease_out_cubic"]


def test_sensory_upgrade_easing_audio_clarity_and_editorial_plate(tmp_path: Path):
    # Role-aware non-linear easing rhythm
    assert pick_camera_easing(1, 3, "auto") == "ease_out_expo"
    assert pick_camera_easing(2, 3, "auto") == "ease_in_out_sine"
    assert pick_camera_easing(3, 3, "auto") == "ease_out_cubic"
    assert pick_camera_easing(1, 3, "ease_in_out_cubic") == "ease_in_out_cubic"

    assert "pow(1-min(1,max(0,(on/72))),3)" in build_eased_progress_expr(72, "ease_out_cubic")
    assert "cos(PI*min(1,max(0,(on/72))))" in build_eased_progress_expr(72, "ease_in_out_sine")

    # Ken Burns dolly-pan + micro-sharpen
    pan_vf = build_still_motion_vf(1080, 1920, 24, 72, "pan_right", easing="ease_in_out_sine")
    assert "1.06+0.04*" in pan_vf
    assert "unsharp=" in pan_vf

    # Broadcast vocal presence EQ + BGM vocal-pocket carving + tuned sidechain + stereo ambient pad
    af = build_hybrid_ducking_audio_filter(
        bgm_tone_filter="highpass=f=80,lowpass=f=6000,",
        bgm_vol_expr="0.08",
        enable_sidechain=True,
    )
    assert "equalizer=f=300:t=q:w=1.2:g=-1.8" in af
    assert "equalizer=f=3200:t=q:w=1.4:g=2.2" in af
    assert "treble=g=1.4:f=8500" in af
    assert "equalizer=f=2200:t=q:w=0.9:g=-3.5" in af
    assert "sidechaincompress=threshold=0.025:ratio=5.5:attack=15:release=380:knee=4:makeup=1" in af
    assert ":c=stereo:" in build_ambient_bgm_lavfi(6.0)

    # Editorial PIL plate rendering in both standard and ASS-safe compact modes
    from PIL import ImageFont

    p_std = render_editorial_scene_plate(
        tmp_path / "plate_std.png",
        width=1080,
        height=1920,
        scene_index=1,
        total_scenes=3,
        topic="为什么本地智能体15秒就能产出电影级短视频？",
        scene_title="开篇破冰：15秒电影级出片",
        narration="今天带你拆解「一键出片」如何达到-16LUFS广播级质感。",
        accent_hex="#D4A359",
        font_picker=lambda _sz: ImageFont.load_default(),
        compact_for_ass=False,
    )
    p_ass = render_editorial_scene_plate(
        tmp_path / "plate_ass.png",
        width=1920,
        height=1080,
        scene_index=2,
        total_scenes=3,
        topic="为什么本地智能体15秒就能产出电影级短视频？",
        scene_title="核心方法",
        narration="通过非线性缓动与人声频率避让槽实现高通透混音。",
        accent_hex="#3FA88C",
        font_picker=lambda _sz: ImageFont.load_default(),
        compact_for_ass=True,
    )
    assert p_std.is_file() and p_std.stat().st_size > 10_000
    assert p_ass.is_file() and p_ass.stat().st_size > 10_000
