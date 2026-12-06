"""End-to-end tests for non-destructive single-shot selective rework via MuseCommander."""
from __future__ import annotations

import hashlib
import math
import struct
import wave
from pathlib import Path
from unittest import mock

from muse.one_click_video import (
    _render_scene_via_comfyui,
    rework_single_shot_via_commander,
    run_one_click_video_via_commander,
)


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _synth_wav(_text: str, out_wav: Path, **_kwargs) -> dict:
    sr = 24000
    dur = 3.0
    n = int(sr * dur)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            val = int(7000 * math.sin(2 * math.pi * 220.0 * (i / sr)))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return {"audio_path": str(out_wav), "duration_seconds": dur, "sample_rate": sr, "engine": "test_wav"}


def test_single_shot_rework_preserves_untouched_shots_and_recovers_from_failure(tmp_path: Path) -> None:
    ws = tmp_path / "rework-ws"
    ws.mkdir(parents=True, exist_ok=True)

    # 1. Produce baseline 3-shot video via MuseCommander
    base = run_one_click_video_via_commander(
        ws,
        topic="Single-shot rework baseline",
        platform="bilibili",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        approved_by="user:rework-owner",
    )
    assert base["ok"] is True
    plan_id = base["plan_id"]
    run_dir = ws / "data" / "one_click_video" / plan_id
    orig_final = run_dir / "final.mp4"
    orig_clip1 = run_dir / "render" / "scene_01.mp4"
    orig_clip2 = run_dir / "render" / "scene_02.mp4"
    orig_clip3 = run_dir / "render" / "scene_03.mp4"
    sha_final_before = _sha256(orig_final)
    sha_c1_before = _sha256(orig_clip1)
    sha_c2_before = _sha256(orig_clip2)
    sha_c3_before = _sha256(orig_clip3)

    # 2. Failed target-shot rework MUST NOT corrupt original video or clips
    def _failing_renderer(**_kwargs):
        raise RuntimeError("simulated diffusion failure")

    failed = rework_single_shot_via_commander(
        ws,
        plan_id,
        scene_id="scene_core",
        revision_reason="Replace core scene lighting",
        revision_prompt="dramatic emerald rim light",
        shot_source="comfyui",
        comfyui_shot_renderer=_failing_renderer,
        approved_by="user:rework-owner",
    )
    assert failed["ok"] is False
    assert failed["original_final_preserved"] is True
    assert _sha256(orig_final) == sha_final_before
    assert _sha256(orig_clip1) == sha_c1_before
    assert _sha256(orig_clip2) == sha_c2_before
    assert _sha256(orig_clip3) == sha_c3_before

    # 3. Retry single-shot rework succeeds, keeps untouched shots & original final.mp4 unchanged, creates v1
    reworked = rework_single_shot_via_commander(
        ws,
        plan_id,
        scene_id="scene_core",
        revision_reason="Replace core scene lighting (retry)",
        revision_prompt="dramatic emerald rim light v2",
        shot_source="pil",
        approved_by="user:rework-owner",
    )
    assert reworked["ok"] is True
    rec = reworked["record"]
    assert rec["scene_id"] == "scene_core"
    assert rec["regenerated_scenes"] == ["scene_core"]
    assert set(rec["untouched_scene_sha256"].keys()) == {"scene_hook", "scene_close"}
    assert rec["full_decode_rc"] == 0
    assert Path(rec["new_final_mp4"]).is_file()
    assert rec["new_final_sha256"] != sha_final_before
    # Original files remain 100% unmodified
    assert _sha256(orig_final) == sha_final_before
    assert _sha256(orig_clip1) == sha_c1_before
    assert _sha256(orig_clip2) == sha_c2_before
    assert _sha256(orig_clip3) == sha_c3_before


def test_wan21_multiframe_selects_vae_decode_tiled() -> None:
    captured_workflow = {}

    class _FakeClient:
        def __init__(self, **_kwargs):
            pass

        def submit_workflow(self, workflow, *, node_allowlist, approved):
            captured_workflow["workflow"] = workflow
            captured_workflow["allowlist"] = node_allowlist
            raise RuntimeError("stop_after_capture")

    probe_res = {
        "online": True,
        "version": "0.23.0",
        "checkpoints": [],
        "diffusion_models": ["wan2.1_t2v_1.3B_fp16.safetensors"],
        "text_encoders": ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
        "vaes": ["wan_2.1_vae.safetensors"],
        "pipeline_mode": "wan21_split",
        "ready_for_diffusion": True,
    }
    with (
        mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=probe_res),
        mock.patch("muse.video_engines.ComfyUIClient", _FakeClient),
    ):
        try:
            _render_scene_via_comfyui(
                Path("out.png"),
                prompt="drone flythrough",
                negative_prompt="blur",
                width=1920,
                height=1080,
                wan21_num_frames=9,
            )
        except RuntimeError as exc:
            assert "stop_after_capture" in str(exc)

    assert captured_workflow["workflow"]["7"]["inputs"]["length"] == 9
    assert captured_workflow["workflow"]["9"]["class_type"] == "VAEDecodeTiled"
    assert "VAEDecodeTiled" in captured_workflow["allowlist"]


def test_omega_film_status_and_rework_shot_api_gates_and_executes(tmp_path: Path) -> None:
    import json
    from muse.omega_api import handle_omega

    ws = tmp_path / "omega-film-ws"
    ws.mkdir(parents=True, exist_ok=True)
    base = run_one_click_video_via_commander(
        ws,
        topic="Omega Film API Single-Shot Rework",
        platform="bilibili",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        approved_by="user:rework-owner",
    )
    assert base["ok"] is True
    plan_id = base["plan_id"]
    orig_final = ws / "data" / "one_click_video" / plan_id / "final.mp4"
    orig_sha = _sha256(orig_final)

    # 1. GET /api/v1/omega/film/status returns sanitized plans without leaking raw host filesystem paths
    st_code, st_body = handle_omega("GET", "/api/v1/omega/film/status", "", b"", ws)
    assert st_code == 200
    fs = st_body["film_status"]
    assert fs["sole_scheduler"] == "MuseCommander"
    assert len(fs["plans"]) == 1
    assert fs["plans"][0]["plan_id"] == plan_id
    assert str(ws) not in json.dumps(fs)

    # 2. POST /api/v1/omega/film/rework-shot enforces confirmation + human identity + plan_id format
    bad_conf_code, _ = handle_omega(
        "POST",
        "/api/v1/omega/film/rework-shot",
        "",
        json.dumps({"plan_id": plan_id, "scene_id": "scene_core", "approved_by": "user:owner", "confirmation": "NO"}).encode("utf-8"),
        ws,
    )
    assert bad_conf_code == 409

    bad_actor_code, _ = handle_omega(
        "POST",
        "/api/v1/omega/film/rework-shot",
        "",
        json.dumps({
            "plan_id": plan_id,
            "scene_id": "scene_core",
            "approved_by": "agent:auto-bot",
            "revision_reason": "bot attempt",
            "confirmation": "REWORK-SINGLE-SHOT",
        }).encode("utf-8"),
        ws,
    )
    assert bad_actor_code == 409

    bad_plan_code, _ = handle_omega(
        "POST",
        "/api/v1/omega/film/rework-shot",
        "",
        json.dumps({
            "plan_id": "../evil",
            "scene_id": "scene_core",
            "approved_by": "user:owner",
            "revision_reason": "traversal",
            "confirmation": "REWORK-SINGLE-SHOT",
        }).encode("utf-8"),
        ws,
    )
    assert bad_plan_code == 400

    # 3. Valid human-approved rework succeeds, creates v1 without modifying original final.mp4, and hides raw host paths
    ok_code, ok_body = handle_omega(
        "POST",
        "/api/v1/omega/film/rework-shot",
        "",
        json.dumps({
            "plan_id": plan_id,
            "scene_id": "scene_core",
            "shot_source": "pil",
            "wan21_num_frames": 1,
            "revision_reason": "Improve core shot contrast",
            "revision_prompt": "high-contrast gold accent diagram",
            "approved_by": "user:rework-owner",
            "confirmation": "REWORK-SINGLE-SHOT",
        }).encode("utf-8"),
        ws,
    )
    assert ok_code == 200, ok_body
    rw = ok_body["rework"]
    assert rw["ok"] is True
    assert rw["record"]["version"] == 1
    assert rw["record"]["new_final_name"] == "rework_v1/final_v1.mp4"
    assert rw["record"]["full_decode_rc"] == 0
    assert _sha256(orig_final) == orig_sha
    assert str(ws) not in json.dumps(ok_body)

