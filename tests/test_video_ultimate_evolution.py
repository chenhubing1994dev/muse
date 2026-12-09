"""Verification tests for Muse Video Ultimate Evolution (Phase 1-3)."""
from __future__ import annotations

import json
import math
import struct
import wave
import zipfile
from pathlib import Path
from unittest import mock

import pytest

from muse.media import discover_media_tools
from muse.one_click_video import SHOT_SOURCES, run_one_click_video_via_commander
from muse.video_compose_quality import render_editorial_scene_plate
from muse.video_product_builder import VideoProductBuilder, VideoProductError
from muse.video_script_director import plan_dynamic_scenes


def _write_tone_wav(path: Path, *, duration_seconds: float = 1.6, freq: float = 280.0) -> None:
    sr = 22050
    total = int(sr * duration_seconds)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(total):
            val = int(12000 * math.sin(2.0 * math.pi * freq * i / sr))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


def _fake_synth(segment_payload, output_wav: Path, **kwargs):
    out = Path(output_wav)
    segs = []
    cur = 0.0
    for item in segment_payload:
        dur = 1.5
        segs.append({
            "text": item["text"],
            "start_seconds": round(cur, 3),
            "end_seconds": round(cur + dur, 3),
            "duration_seconds": dur,
        })
        cur += dur
    _write_tone_wav(out, duration_seconds=cur)
    return {
        "narration_wav": str(out),
        "segments": segs,
        "total_duration_seconds": round(cur, 3),
        "engine": "stub_test_tts",
        "model_repo": "test/stub",
        "model_revision": "test",
        "license": "MIT",
    }


def test_script_director_offline_fallback():
    scenes, prov = plan_dynamic_scenes(
        "本地 AI 工作流提效",
        platform="douyin",
        language="zh-CN",
        endpoint="http://127.0.0.1:19999/v1",
        timeout_seconds=1.0,
    )
    assert len(scenes) >= 3
    assert prov["source"] == "deterministic_template_fallback"


def test_script_director_local_llm_success_and_cantonese_check():
    mock_payload = {
        "scenes": [
            {
                "title": "三秒破局",
                "narration": "點解好多人用 AI 反而更慢？其實問題唔喺模型，而喺流程。",
                "visual_prompt": "Editorial studio dark obsidian gold dramatic light",
                "camera_move": "zoom_in",
                "accent_hex": "#D4A359",
                "highlight_keywords": ["流程", "提效"],
            },
            {
                "title": "核心拆解",
                "narration": "將重複步驟交畀統一指揮官同本地緩存，每次改稿唔使重頭算。",
                "visual_prompt": "Sleek modular pipeline nodes glowing warm amber",
                "camera_move": "pan_right",
                "accent_hex": "#3FA88C",
                "highlight_keywords": ["統一指揮官", "本地緩存"],
            },
            {
                "title": "行動收束",
                "narration": "即刻試下呢套本地工作流，每日慳返兩小時專注創作。",
                "visual_prompt": "Minimalist studio desk golden hour warm glow",
                "camera_move": "zoom_out",
                "accent_hex": "#5E8BFF",
                "highlight_keywords": ["本地工作流"],
            },
        ]
    }
    with mock.patch(
        "muse.video_script_director.probe_loaded_local_chat_model",
        return_value=("qwen-local-test", "loaded_v0"),
    ), mock.patch(
        "muse.video_script_director._request_llm_script",
        return_value=mock_payload,
    ):
        scenes, prov = plan_dynamic_scenes(
            "本地 AI 工作流",
            platform="douyin",
            language="zh-HK",
        )
    assert prov["source"] == "local_llm"
    assert prov["model_id"] == "qwen-local-test"
    assert len(scenes) == 3
    assert scenes[0]["highlight_keywords"] == ["流程", "提效"]


def test_editorial_plate_with_highlight_keywords_and_ass_safe_zone(tmp_path: Path):
    from PIL import ImageFont

    out = tmp_path / "plate.png"
    res = render_editorial_scene_plate(
        out,
        width=720,
        height=1280,
        scene_index=1,
        total_scenes=3,
        topic="测试高亮关键词与 ASS 留白",
        scene_title="黄金前 3 秒",
        narration="开启 ASS 卡拉 OK 字幕时底部留空，顶部显示关键词徽章。",
        accent_hex="#D4A359",
        font_picker=lambda _sz: ImageFont.load_default(),
        compact_for_ass=True,
        highlight_keywords=["黄金3秒", "ASS安全区"],
    )
    assert res.is_file() and res.stat().st_size > 1024


def test_hybrid_hook_and_nle_zip_tamper_verification(tmp_path: Path):
    inventory = discover_media_tools()
    if not any(t.tool_id == "ffmpeg" for t in inventory.tools):
        pytest.skip("ffmpeg not installed on host")
    assert "hybrid_hook" in SHOT_SOURCES

    comfy_calls = 0

    def fake_comfy_renderer(output_png: Path, **kwargs):
        nonlocal comfy_calls
        comfy_calls += 1
        from PIL import Image

        Image.new("RGB", (720, 1280), (24, 32, 48)).save(output_png, format="PNG")
        return output_png

    def failing_wan(**kwargs):
        raise RuntimeError("wan21 offline in test")

    result = run_one_click_video_via_commander(
        tmp_path,
        topic="测试混合路由与 NLE 归档校验",
        platform="douyin",
        language="zh-CN",
        commander_root=tmp_path / "commander",
        products_dir=tmp_path / "products",
        narration_synthesizer=_fake_synth,
        shot_source="hybrid_hook",
        wan21_video_renderer=failing_wan,
        comfyui_shot_renderer=fake_comfy_renderer,
    )
    assert result["ok"] is True, result
    assert comfy_calls == 1  # Only scene 1 routed to AI fallback; scenes 2..N stayed PIL

    pkg = result["product"]
    init_id = pkg["initiative_id"]
    ver_id = pkg["version_id"]
    # Verify NLE files are archived in product.zip and pass verify_path
    with zipfile.ZipFile(pkg["zip_path"], "r") as zf:
        names = set(zf.namelist())
    assert "nle_interchange/timeline.otio" in names
    assert "nle_interchange/jianying_draft/draft_content.json" in names
    assert "nle_interchange/cover.png" in names

    VideoProductBuilder.verify_path(tmp_path / "products", init_id, ver_id)

    # Tamper with an NLE file on disk -> verify_path must fail closed!
    otio_file = Path(pkg["product_dir"]) / "nle_interchange" / "timeline.otio"
    otio_file.write_text('{"tampered": true}', encoding="utf-8")
    with pytest.raises(VideoProductError):
        VideoProductBuilder.verify_path(tmp_path / "products", init_id, ver_id)
