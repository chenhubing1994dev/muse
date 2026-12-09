from __future__ import annotations

import json
import math
import struct
import wave
import zipfile
from pathlib import Path

import pytest

from muse.media import discover_media_tools
from muse.one_click_video import run_one_click_video_via_commander
from muse.video_compose_quality import (
    COLOR_GRADE_PRESETS,
    build_color_grade_vf,
    build_eased_progress_expr,
    build_hybrid_ducking_audio_filter,
    build_still_motion_vf,
    compute_bounded_scene_workers,
)
from muse.video_hyperfusion_engine import (
    allocate_karaoke_centiseconds,
    build_cinematic_ass_subtitles,
    build_jianying_draft_bundle,
    build_opentimelineio_document,
    compute_energy_keep_windows,
    detect_adaptive_scene_cuts,
    hex_to_ass_color,
    load_top20_hyperfusion_manifest,
    split_cjk_balanced_lines,
    summarize_top20_hyperfusion,
)
from muse.video_product_builder import VideoProductBuilder


def _write_speech_with_silence_wav(path: Path) -> Path:
    """Create a 2.4s WAV with two speech bursts separated by a 0.65s silent dead-air gap."""
    rate = 22050
    total_s = 2.4
    n_frames = int(rate * total_s)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        buf = bytearray()
        for i in range(n_frames):
            t = i / rate
            in_burst = (0.15 <= t <= 0.85) or (1.50 <= t <= 2.20)
            amp = 13000 if in_burst else 12
            sample = int(amp * math.sin(2.0 * math.pi * 240.0 * t))
            buf.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(buf))
    return path


def test_top20_github_hyperfusion_manifest_and_license_gates():
    manifest = load_top20_hyperfusion_manifest()
    assert manifest["schema_version"] == 1
    assert len(manifest["repositories"]) == 20

    summary = summarize_top20_hyperfusion(commercial=True)
    assert summary["repository_count"] == 20
    assert summary["total_community_stars"] > 400_000
    assert summary["commander_is_sole_scheduler"] is True
    # Remotion has custom commercial threshold -> blocked by default for unverified commercial flag
    assert "remotion" in summary["commercial_blocked_repos"]
    # GPL/AGPL projects are strictly isolated as external_process_only
    for copyleft_id in ("moneyprinterv2", "videocaptioner", "moneyprinterplus"):
        assert copyleft_id in summary["isolated_or_reference_repos"]
        assert copyleft_id not in summary["clean_room_active_repos"]
    # Permissive projects power clean-room algorithms
    for perm_id in ("moneyprinterturbo", "videolingo", "whisperx", "auto_editor", "pyjianyingdraft", "opentimelineio"):
        assert perm_id in summary["clean_room_active_repos"]


def test_cjk_balanced_splitting_and_netflix_ass_karaoke():
    text = "今日同大家拆解一個關鍵主題：為什麼本地智能體可以實現電影級一鍵出片？"
    lines = split_cjk_balanced_lines(text, max_units_per_line=18.0, max_lines=2)
    assert len(lines) == 2
    assert not lines[1].startswith(("。", "！", "？", "，", "："))

    assert hex_to_ass_color("#D4A359", alpha=0) == "&H0059A3D4"
    alloc = allocate_karaoke_centiseconds([("今", 1.0), ("日", 1.0), ("AI", 1.1)], 125)
    assert sum(alloc) == 125
    assert all(x >= 1 for x in alloc)

    ass_doc = build_cinematic_ass_subtitles(
        [
            {"text": "第一幕：由統一指揮官規劃分鏡與配音。", "start_seconds": 0.0, "end_seconds": 2.2},
            {"text": "第二幕：逐幀校驗響度與畫面質感！", "start_seconds": 2.2, "end_seconds": 4.5},
        ],
        width=1080,
        height=1920,
        karaoke=True,
    )
    assert "PlayResX: 1080" in ass_doc
    assert "PlayResY: 1920" in ass_doc
    assert r"{\kf" in ass_doc
    assert r"\blur0.8" in ass_doc
    assert r"\fad(110,120)" in ass_doc
    assert r"\fscx97\fscy97\t(0,130,\fscx100\fscy100)" in ass_doc
    assert r"{\k" in ass_doc
    assert "Dialogue: 0," in ass_doc


def test_auto_editor_energy_keep_windows_and_pyscenedetect_adaptive_cuts(tmp_path: Path):
    wav = _write_speech_with_silence_wav(tmp_path / "bursts.wav")
    pacing = compute_energy_keep_windows(wav, min_cut_gap_ms=250)
    assert pacing["total_duration_seconds"] == pytest.approx(2.4, abs=0.05)
    assert len(pacing["windows"]) == 2
    assert pacing["saved_seconds"] > 0.25

    # Fast pan baseline = 6.0, true hard scene cut spike at frame 30 = 42.0, flash too close at 34 = 38.0
    scores = [6.0] * 72
    scores[30] = 42.0
    scores[34] = 38.0  # suppressed by min_scene_seconds=0.6 at 24fps (14 frames)
    cuts = detect_adaptive_scene_cuts(scores, fps=24.0, min_scene_seconds=0.6)
    assert len(cuts) == 1
    assert cuts[0]["frame"] == 30
    assert cuts[0]["adaptive_ratio"] > 5.0


def test_eased_camera_curves_color_science_and_hybrid_sidechain():
    cubic = build_eased_progress_expr(72, "ease_in_out_cubic")
    expo = build_eased_progress_expr(72, "ease_out_expo")
    assert "pow(-2*(on/72)+2,3)" in cubic
    assert "pow(2,-8*(on/72))" in expo

    for preset_name in COLOR_GRADE_PRESETS:
        grade = build_color_grade_vf(preset_name)
        assert "colorbalance=" in grade

    vf = build_still_motion_vf(
        1080, 1920, 24, 72, "slow_zoom_in", easing="ease_in_out_cubic", color_grade="cinema_teal_orange"
    )
    assert "scale=1350:2400:flags=lanczos" in vf
    assert "colorbalance=" in vf
    assert vf.endswith("format=yuv420p")

    af = build_hybrid_ducking_audio_filter(
        bgm_tone_filter="highpass=f=80,lowpass=f=6000,",
        bgm_vol_expr="0.08",
        enable_sidechain=True,
    )
    assert "sidechaincompress=" in af
    assert "loudnorm=I=-16:TP=-1.5:LRA=11[out]" in af

    assert compute_bounded_scene_workers(1) == 1
    assert 1 <= compute_bounded_scene_workers(6) <= 4
    assert compute_bounded_scene_workers(6, max_workers=3) == 3


def test_otio_and_jianying_nle_interchange_schemas():
    scenes = [
        {"id": "s1", "title": "開篇", "visual_prompt": "Opening shot", "narration": "第一句旁白"},
        {"id": "s2", "title": "收尾", "visual_prompt": "Closing shot", "narration": "第二句旁白"},
    ]
    segments = [
        {"scene_id": "s1", "text": "第一句旁白", "start_seconds": 0.0, "end_seconds": 2.0, "duration_seconds": 2.0},
        {"scene_id": "s2", "text": "第二句旁白", "start_seconds": 2.0, "end_seconds": 4.5, "duration_seconds": 2.5},
    ]
    otio = build_opentimelineio_document(
        title="Muse OTIO Test",
        fps=24,
        width=1080,
        height=1920,
        scenes=scenes,
        segments=segments,
        boundary_transitions=[0.35],
    )
    assert otio["OTIO_SCHEMA"] == "Timeline.1"
    v_track = otio["tracks"]["children"][0]
    assert v_track["kind"] == "Video"
    assert any(item["OTIO_SCHEMA"] == "Transition.1" for item in v_track["children"])

    jy = build_jianying_draft_bundle(
        draft_id="test-draft-001",
        title="Muse Jianying Test",
        width=1080,
        height=1920,
        fps=24,
        scenes=scenes,
        segments=segments,
    )
    dc = jy["draft_content"]
    assert dc["duration"] == 4_500_000
    assert dc["canvas_config"] == {"width": 1080, "height": 1920, "ratio": "9:16"}
    assert len(dc["materials"]["videos"]) == 2
    assert len(dc["materials"]["texts"]) == 2
    track_types = [t["type"] for t in dc["tracks"]]
    assert track_types == ["video", "text", "audio"]


def test_end_to_end_commander_hyperfusion_one_click_video(tmp_path: Path):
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
        rate = 22050
        n_frames = int(rate * cursor)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            frames = bytearray()
            for i in range(n_frames):
                env = 0.65 + 0.30 * math.sin(2.0 * math.pi * 2.5 * i / rate)
                val = int(12000 * env * math.sin(2.0 * math.pi * 250.0 * i / rate))
                frames.extend(struct.pack("<h", val))
            wf.writeframes(bytes(frames))
        return {
            "narration_wav": str(out_wav),
            "segments": segments,
            "total_duration_seconds": round(cursor, 3),
            "engine": "stub_hyperfusion_tts",
            "model_repo": "test/stub",
            "model_revision": "test",
            "license": "MIT",
        }

    result = run_one_click_video_via_commander(
        tmp_path,
        topic="二十大開源項目超融合電影級成片測試",
        platform="douyin",
        language="zh-HK",
        commander_root=tmp_path / "commander",
        products_dir=tmp_path / "products",
        narration_synthesizer=fake_synthesizer,
        shot_source="pil",
        camera_easing="ease_in_out_cubic",
        color_grade="cinema_teal_orange",
        max_scene_workers=2,
    )
    assert result["ok"] is True, result
    assert result["qa"]["passed"] is True

    pkg = result["product"]
    product_dir = Path(pkg["product_dir"])
    # Verify VideoProductBuilder strict integrity gate still passes with archived scene_assets
    verified = VideoProductBuilder.verify_path(tmp_path / "products", pkg["initiative_id"], pkg["version_id"])
    assert verified["validated"] is True

    # Verify NLE sidecars (ASS karaoke, OpenTimelineIO, Jianying draft) & archived per-scene clips
    assert (product_dir / "nle_interchange" / "subtitles.ass").is_file()
    assert (product_dir / "nle_interchange" / "timeline.otio").is_file()
    assert (product_dir / "nle_interchange" / "jianying_draft" / "draft_content.json").is_file()

    with zipfile.ZipFile(product_dir / "product.zip", "r") as zf:
        names = set(zf.namelist())
        assert "scenes/scene_01.mp4" in names
        assert "scenes/scene_02.mp4" in names
        assert "scenes/scene_03.mp4" in names

    compose_state = json.loads(
        (tmp_path / "data" / "one_click_video" / result["plan_id"] / "compose_video.json").read_text(encoding="utf-8")
    )
    assert compose_state["camera_easing"] == "ease_in_out_cubic"
    assert compose_state["color_grade"] == "cinema_teal_orange"
    assert compose_state["audio_mix_mode"] == "subtitle_envelope+amix_loudnorm"
    assert compose_state["sidechain_ducking_active"] is True
