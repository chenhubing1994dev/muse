"""Checkpoint 015 regression & hardening tests:
- Wan 2.1 software workflow validation, VAEDecodeTiled policy, execution record verification,
  ComfyUI fast-fail on execution_error, cancel_check interruption, and output image validation
- Video Factory product package QA-fail hard-block & explicit PENDING_HUMAN_REVIEW separation
- Super Agent approval token empty-suffix actor rejection & task-vs-artifact SHA-256 consistency
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def test_wan21_workflow_validation_tiling_and_execution_record_verification() -> None:
    from muse.one_click_video import (
        build_wan21_workflow,
        validate_wan21_workflow,
        verify_wan21_execution_record,
    )

    # S0 (1 frame): VAEDecode allowed
    wf_s0, allow_s0 = build_wan21_workflow(
        prompt="cinematic finance desk",
        negative_prompt="blurry",
        width=1920,
        height=1080,
        num_frames=1,
        diffusion_model="wan2.1_t2v_1.3B_fp16.safetensors",
        text_encoder="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        vae="wan_2.1_vae.safetensors",
    )
    val_s0 = validate_wan21_workflow(wf_s0, target_frames=1, allowed_nodes=allow_s0)
    assert val_s0["valid"] is True
    assert val_s0["vae_node"] == "VAEDecode"

    # S1/S2/S3 (5, 9, 17 frames): VAEDecodeTiled required and valid
    for frames in (5, 9, 17):
        wf, allow = build_wan21_workflow(
            prompt="dynamic market chart camera push",
            negative_prompt="lowres",
            width=1920,
            height=1080,
            num_frames=frames,
            diffusion_model="wan2.1_t2v_1.3B_fp16.safetensors",
            text_encoder="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            vae="wan_2.1_vae.safetensors",
        )
        res = validate_wan21_workflow(wf, target_frames=frames, allowed_nodes=allow)
        assert res["valid"] is True
        assert res["vae_node"] == "VAEDecodeTiled"

    # Reject plain VAEDecode for multi-frame (frames > 1)
    wf_bad = dict(wf_s0)
    wf_bad["7"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": 480, "height": 320, "length": 9, "batch_size": 1}}
    val_bad = validate_wan21_workflow(wf_bad, target_frames=9, allowed_nodes=allow_s0)
    assert val_bad["valid"] is False
    assert any("VAEDecodeTiled" in err for err in val_bad["errors"])

    # Reject invalid tiling params (overlap >= tile_size)
    wf_bad_tile, allow_tile = build_wan21_workflow(
        prompt="test",
        negative_prompt="",
        width=480,
        height=320,
        num_frames=5,
        diffusion_model="m.safetensors",
        text_encoder="t.safetensors",
        vae="v.safetensors",
    )
    wf_bad_tile["9"]["inputs"]["overlap"] = 256
    val_bad_tile = validate_wan21_workflow(wf_bad_tile, target_frames=5, allowed_nodes=allow_tile)
    assert val_bad_tile["valid"] is False
    assert any("overlap" in err for err in val_bad_tile["errors"])

    # Execution record verification: workflow JSON alone with error status must NOT pass
    failed_history = {
        "prompt": [0, "pid-1", wf_bad_tile, {}, ["10"]],
        "status": {
            "status_str": "error",
            "completed": False,
            "messages": [["execution_error", {"node_id": "9", "node_type": "VAEDecodeTiled", "exception_message": "HIP error: unspecified launch failure"}]],
        },
        "outputs": {},
    }
    exec_fail = verify_wan21_execution_record(failed_history, expected_vae_node="VAEDecodeTiled")
    assert exec_fail["verified"] is False
    assert exec_fail["vae_node_executed"] is False
    assert "HIP error" in (exec_fail["error_message"] or "")

    # Completed execution with SaveImage output + executed VAEDecodeTiled node passes
    ok_wf, _ = build_wan21_workflow(
        prompt="test",
        negative_prompt="",
        width=480,
        height=320,
        num_frames=5,
        diffusion_model="m.safetensors",
        text_encoder="t.safetensors",
        vae="v.safetensors",
    )
    ok_history = {
        "prompt": [0, "pid-2", ok_wf, {}, ["10"]],
        "status": {
            "status_str": "success",
            "completed": True,
            "messages": [
                ["execution_start", {"prompt_id": "pid-2"}],
                ["execution_cached", {"nodes": []}],
                ["execution_success", {"prompt_id": "pid-2"}],
            ],
        },
        "outputs": {"10": {"images": [{"filename": "muse_wan21_shot_00001_.png", "subfolder": "", "type": "output"}]}},
    }
    exec_ok = verify_wan21_execution_record(ok_history, expected_vae_node="VAEDecodeTiled")
    assert exec_ok["verified"] is True
    assert exec_ok["vae_node_executed"] is True


def test_wan21_render_fast_fail_on_error_and_cancel(tmp_path: Path) -> None:
    from muse.one_click_video import _render_scene_via_comfyui

    fake_probe = {
        "online": True,
        "version": "0.23.0",
        "checkpoints": [],
        "diffusion_models": ["wan2.1_t2v_1.3B_fp16.safetensors"],
        "text_encoders": ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
        "vaes": ["wan_2.1_vae.safetensors"],
        "pipeline_mode": "wan21_split",
    }

    class _ErrorClient:
        def __init__(self, **_kw):
            pass

        def submit_workflow(self, _wf, **_kw):
            return {"prompt_id": "pid-err-1"}

        def history(self, _pid):
            return {
                "pid-err-1": {
                    "status": {
                        "status_str": "error",
                        "messages": [["execution_error", {"node_type": "VAEDecodeTiled", "exception_message": "HIP OOM"}]],
                    },
                    "outputs": {},
                }
            }

    # 1. Fast-fail on ComfyUI execution_error (must raise RuntimeError immediately, not TimeoutError)
    with mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=fake_probe), \
         mock.patch("muse.video_engines.ComfyUIClient", _ErrorClient):
        with pytest.raises(RuntimeError, match="HIP OOM"):
            _render_scene_via_comfyui(
                tmp_path / "shot.png",
                prompt="test",
                negative_prompt="",
                width=480,
                height=320,
                timeout_seconds=10.0,
                wan21_num_frames=5,
            )

    # 2. Clean cancellation via cancel_check
    class _PendingClient:
        def __init__(self, **_kw):
            pass

        def submit_workflow(self, _wf, **_kw):
            return {"prompt_id": "pid-cancel-1"}

        def history(self, _pid):
            return {}

    with mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=fake_probe), \
         mock.patch("muse.video_engines.ComfyUIClient", _PendingClient):
        with pytest.raises(InterruptedError, match="cancelled"):
            _render_scene_via_comfyui(
                tmp_path / "shot_cancel.png",
                prompt="test",
                negative_prompt="",
                width=480,
                height=320,
                timeout_seconds=10.0,
                wan21_num_frames=5,
                cancel_check=lambda: True,
            )


def test_video_product_package_qa_hard_block_and_unreviewed_status(tmp_path: Path) -> None:
    from muse.video_production_templates import build_video_product_package, verify_video_product_package

    run_dir = tmp_path / "vid-qa-block-test"
    run_dir.mkdir()
    (run_dir / "final.mp4").write_bytes(b"fake-mp4-bytes-for-package-test")
    (run_dir / "plan_script.json").write_text(json.dumps({"title": "test"}), encoding="utf-8")

    # 1. Failed video_quality_report MUST hard-block ZIP creation
    with pytest.raises(ValueError, match="hard-blocked"):
        build_video_product_package(
            run_dir,
            extra_reports={"video_quality_report": {"passed": False, "delivery_blocked": True, "failed_checks": ["black_frame_ratio_ok"]}},
        )
    assert not (run_dir / "product_package.zip").exists()

    # 2. Failed audio_quality_report MUST hard-block ZIP creation
    with pytest.raises(ValueError, match="hard-blocked"):
        build_video_product_package(
            run_dir,
            extra_reports={"audio_quality_report": {"passed": False, "failed_checks": ["clipping_free"]}},
        )
    assert not (run_dir / "product_package.zip").exists()

    # 3. Failed qa_report.json on disk MUST hard-block ZIP creation
    (run_dir / "qa_report.json").write_text(json.dumps({"status": "failed", "errors": ["corrupt_frame"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="hard-blocked"):
        build_video_product_package(run_dir)
    assert not (run_dir / "product_package.zip").exists()

    # 4. Passing QA builds ZIP but MUST explicitly mark PENDING_HUMAN_REVIEW (not final_qualified_product)
    (run_dir / "qa_report.json").write_text(json.dumps({"status": "passed", "errors": []}), encoding="utf-8")
    pkg = build_video_product_package(
        run_dir,
        extra_reports={"video_quality_report": {"passed": True, "delivery_blocked": False}},
    )
    assert pkg["ok"] is True
    assert pkg["manifest"]["review_status"] == "PENDING_HUMAN_REVIEW"
    assert pkg["manifest"]["human_review_completed"] is False
    assert pkg["manifest"]["final_qualified_product"] is False

    ver = verify_video_product_package(pkg["zip_path"])
    assert ver["ok"] is True
    assert ver["review_status"] == "PENDING_HUMAN_REVIEW"
    assert ver["human_review_completed"] is False
    assert ver["final_qualified_product"] is False


def test_super_agent_approval_empty_actor_and_task_artifact_consistency(tmp_path: Path) -> None:
    from muse.muse_commander import MuseCommander
    from muse.super_agent_lifecycle import validate_approval_token, verify_task_artifact_consistency

    future = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    # Empty suffix human identities must be rejected
    for bad_actor in ("user:", "human:", "user:   ", "human:\t"):
        with pytest.raises(PermissionError):
            validate_approval_token(
                token_id="tok-empty-actor",
                task_id="t-1",
                requested_task_id="t-1",
                action_scope="dispatch",
                requested_scope="dispatch",
                actor=bad_actor,
                expires_at=future,
            )

    # Task status vs artifact consistency check via sole MuseCommander + TaskQueue
    cmd_root = tmp_path / "data" / "commander"
    artifact = tmp_path / "artifacts" / "out.bin"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"real-artifact-content-ckpt015")
    good_hash = _sha256_file(artifact)

    with MuseCommander(cmd_root) as commander:
        sub = commander.submit_goal(
            "Artifact consistency check",
            [{
                "key": "step_artifact",
                "title": "consistency check task",
                "role": "research",
                "objective": "produce verifiable artifact",
                "handler": "test.noop",
                "risk_override": "low",
                "payload": {"artifact_path": str(artifact)},
            }],
            plan_id="plan-ckpt015-consistency",
        )
        tid = sub["tickets"][0]["task_id"]
        commander.queue.claim_next(worker_id="w-test", task_id=tid)
        commander.queue.finish(
            tid,
            status="succeeded",
            result={"artifact_path": str(artifact), "artifact_sha256": good_hash},
            worker_id="w-test",
        )

    ok_check = verify_task_artifact_consistency(
        cmd_root,
        tid,
        expected_artifacts=[{"path": str(artifact), "expected_sha256": good_hash}],
    )
    assert ok_check["consistent"] is True
    assert ok_check["sole_scheduler"] == "MuseCommander"
    assert ok_check["issues"] == []

    # Tamper artifact on disk -> consistency MUST fail
    artifact.write_bytes(b"tampered-bytes")
    tamper_check = verify_task_artifact_consistency(
        cmd_root,
        tid,
        expected_artifacts=[{"path": str(artifact), "expected_sha256": good_hash}],
    )
    assert tamper_check["consistent"] is False
    assert any("sha256_mismatch" in i for i in tamper_check["issues"])

    # Delete artifact -> consistency MUST fail
    artifact.unlink()
    missing_check = verify_task_artifact_consistency(
        cmd_root,
        tid,
        expected_artifacts=[{"path": str(artifact), "expected_sha256": good_hash}],
    )
    assert missing_check["consistent"] is False
    assert any("missing" in i for i in missing_check["issues"])
