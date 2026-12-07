"""Checkpoint 020: Wan 2.1 software layer, Video Factory provenance binding, ZIP security, Dashboard HTTP E2E & governance regression."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

import pytest

from muse.entrypoint_registry import DEBT_CEILING, audit_omega_post_routes
from muse.one_click_video import (
    _render_scene_via_comfyui,
    build_wan21_workflow,
    validate_wan21_workflow,
    verify_wan21_execution_record,
)
from muse.video_production_templates import (
    build_video_product_package,
    compute_video_delivery_status,
    record_video_human_review,
    verify_video_product_package,
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _make_real_mp4(dest: Path, *, color: str = "blue", duration: float = 1.0) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        dest.write_bytes(b"\x00\x00\x00\x18ftypmp42" + color.encode("utf-8") * 64)
        return dest
    cmd = [
        ffmpeg,
        "-y",
        "-f", "lavfi", "-i", f"color=c={color}:s=320x240:d={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest",
        str(dest),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    assert proc.returncode == 0, f"ffmpeg failed: {proc.stderr}"
    return dest


def _seed_video_run(
    root: Path,
    plan_id: str = "vid-ckpt020-e2e",
    *,
    project_id: str = "proj-ckpt020",
    qa_passed: bool = True,
    with_provenance: bool = True,
) -> Path:
    run_dir = root / plan_id
    run_dir.mkdir(parents=True, exist_ok=True)
    _make_real_mp4(run_dir / "final.mp4", color="navy", duration=1.0)
    (run_dir / "plan_script.json").write_text(
        json.dumps({"plan_id": plan_id, "project_id": project_id, "title": "Ckpt020 Test"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (run_dir / "qa_report.json").write_text(
        json.dumps({"status": "passed" if qa_passed else "failed", "passed": qa_passed}, ensure_ascii=False),
        encoding="utf-8",
    )
    rep_dir = run_dir / "package_reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / "video_quality_report.json").write_text(
        json.dumps({"passed": qa_passed, "failed_checks": [] if qa_passed else ["black_frames"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (rep_dir / "audio_quality_report.json").write_text(
        json.dumps({"passed": qa_passed, "failed_checks": [] if qa_passed else ["clipping"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    if with_provenance:
        (run_dir / "wan21_execution.json").write_text(
            json.dumps(
                {
                    "prompt_id": "real-prompt-9a8b7c6d",
                    "comfyui_task_id": "comfy-task-001",
                    "workflow_sha256": "a" * 64,
                    "model_identity": "wan2.1_t2v_1.3B_fp16+umt5_xxl+wan_2.1_vae",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return run_dir


def test_wan21_workflow_s0_to_s3_and_anti_forgery(tmp_path: Path) -> None:
    models = {
        "diffusion_model": "wan2.1_t2v_1.3B_fp16.safetensors",
        "text_encoder": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "vae": "wan_2.1_vae.safetensors",
    }
    for frames, expected_vae in [(1, "VAEDecode"), (5, "VAEDecodeTiled"), (9, "VAEDecodeTiled"), (17, "VAEDecodeTiled")]:
        wf, allow = build_wan21_workflow(
            prompt="cinematic ocean waves at dawn",
            negative_prompt="blurry",
            width=1920,
            height=1080,
            num_frames=frames,
            **models,
        )
        chk = validate_wan21_workflow(wf, target_frames=frames, allowed_nodes=allow)
        assert chk["valid"] is True
        assert chk["vae_node"] == expected_vae

    wf9, _ = build_wan21_workflow(
        prompt="cinematic ocean waves",
        negative_prompt="blurry",
        width=1920,
        height=1080,
        num_frames=9,
        **models,
    )
    wf9_sha = hashlib.sha256(
        json.dumps(wf9, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    out_file = tmp_path / "wan_s2.mp4"
    out_file.write_bytes(b"real-video-bytes-placeholder-for-unit-test")
    out_sha = _sha256_file(out_file)

    valid_history = {
        "prompt": [1, "real-uuid-12345", wf9],
        "status": {"status_str": "success", "completed": True, "messages": []},
        "outputs": {"10": {"images": [{"filename": "out.png"}]}},
    }
    ok_res = verify_wan21_execution_record(
        valid_history,
        expected_vae_node="VAEDecodeTiled",
        expected_prompt_id="real-uuid-12345",
        expected_workflow_sha256=wf9_sha,
        expected_models=models,
        expected_frames=9,
        actual_frames=9,
        output_path=out_file,
        expected_output_sha256=out_sha,
    )
    assert ok_res["verified"] is True
    assert ok_res["runtime_verified_eligible"] is True

    # Reject forged prompt_id, wrong workflow hash, wrong model, wrong actual_frames, wrong output hash
    forged_history = {
        "prompt": [1, "forged-prompt-001", wf9],
        "status": {"status_str": "success", "completed": True, "messages": []},
        "outputs": {"10": {"images": [{"filename": "out.png"}]}},
    }
    bad = verify_wan21_execution_record(
        forged_history,
        expected_vae_node="VAEDecodeTiled",
        expected_prompt_id="forged-prompt-001",
        expected_workflow_sha256="b" * 64,
        expected_models={**models, "vae": "other_vae.safetensors"},
        expected_frames=9,
        actual_frames=1,
        output_path=out_file,
        expected_output_sha256="c" * 64,
    )
    assert bad["verified"] is False
    assert bad["runtime_verified_eligible"] is False
    reasons = " ".join(bad["rejection_reasons"])
    assert "forged_prompt_id" in reasons
    assert "workflow_sha256_mismatch" in reasons
    assert "model_mismatch" in reasons
    assert "actual_frames_mismatch" in reasons
    assert "output_sha256_mismatch" in reasons


def test_wan21_comfyui_adapter_cancel_and_error_fast_fail(tmp_path: Path) -> None:
    fake_probe = {
        "online": True,
        "version": "0.3.0",
        "checkpoints": [],
        "diffusion_models": ["wan2.1_t2v_1.3B_fp16.safetensors"],
        "text_encoders": ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
        "vaes": ["wan_2.1_vae.safetensors"],
        "pipeline_mode": "wan21_split",
    }
    mock_client = mock.MagicMock()
    mock_client.submit_workflow.return_value = {"prompt_id": "pid-err-1"}
    mock_client.history.return_value = {
        "pid-err-1": {
            "status": {
                "status_str": "error",
                "messages": [["execution_error", {"exception_message": "HIP OOM"}]],
            }
        }
    }
    with mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=fake_probe), \
         mock.patch("muse.video_engines.ComfyUIClient", return_value=mock_client):
        with pytest.raises(RuntimeError, match="HIP OOM"):
            _render_scene_via_comfyui(
                tmp_path / "shot.png",
                prompt="test",
                negative_prompt="",
                width=480,
                height=320,
                wan21_num_frames=5,
            )

    with mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=fake_probe), \
         mock.patch("muse.video_engines.ComfyUIClient", return_value=mock_client), \
         mock.patch("urllib.request.build_opener") as mock_opener:
        mock_opener.return_value.open.return_value = mock.MagicMock()
        with pytest.raises(InterruptedError, match="cancelled"):
            _render_scene_via_comfyui(
                tmp_path / "shot2.png",
                prompt="test",
                negative_prompt="",
                width=480,
                height=320,
                wan21_num_frames=5,
                cancel_check=lambda: True,
            )


def test_video_delivery_provenance_binding_and_invalidation(tmp_path: Path) -> None:
    run_dir = _seed_video_run(tmp_path, "vid-prov-01")
    rev = record_video_human_review(
        run_dir,
        reviewer="user:alice",
        visual_decision="approved",
        listening_decision="approved",
    )
    assert rev["human_review"]["prompt_id"] == "real-prompt-9a8b7c6d"
    assert rev["human_review"]["comfyui_task_id"] == "comfy-task-001"
    assert rev["human_review"]["workflow_sha256"] == "a" * 64
    assert "wan2.1_t2v_1.3B_fp16" in rev["human_review"]["model_identity"]

    pkg = build_video_product_package(run_dir, require_human_approval=True)
    assert pkg["ok"] is True
    assert pkg["manifest"]["prompt_id"] == "real-prompt-9a8b7c6d"
    assert pkg["manifest"]["workflow_sha256"] == "a" * 64

    st_ok = compute_video_delivery_status(run_dir)
    assert st_ok["overall_status"] == "FINAL_QUALIFIED"
    assert st_ok["can_download_final_product"] is True

    # Mutate prompt_id -> old approval & ZIP invalidated
    exec_file = run_dir / "wan21_execution.json"
    orig_exec = json.loads(exec_file.read_text(encoding="utf-8"))
    exec_file.write_text(json.dumps({**orig_exec, "prompt_id": "real-prompt-changed"}), encoding="utf-8")
    st_p = compute_video_delivery_status(run_dir)
    assert st_p["stale_human_review"] is True
    assert st_p["human_review_stale_reason"] == "prompt_id_mismatch"
    assert st_p["stale_package_zip"] is True
    assert st_p["overall_status"] == "PENDING_HUMAN_REVIEW"
    assert st_p["can_download_final_product"] is False

    # Mutate workflow_sha256 -> invalidated
    exec_file.write_text(json.dumps({**orig_exec, "workflow_sha256": "b" * 64}), encoding="utf-8")
    st_w = compute_video_delivery_status(run_dir)
    assert st_w["stale_human_review"] is True
    assert st_w["human_review_stale_reason"] == "workflow_sha256_mismatch"
    assert st_w["stale_package_zip"] is True

    # Mutate model_identity -> invalidated
    exec_file.write_text(json.dumps({**orig_exec, "model_identity": "other-model-v2"}), encoding="utf-8")
    st_m = compute_video_delivery_status(run_dir)
    assert st_m["stale_human_review"] is True
    assert st_m["human_review_stale_reason"] == "model_identity_mismatch"
    assert st_m["stale_package_zip"] is True


def test_video_zip_security_concurrent_toctou_and_zero_extract_on_failure(tmp_path: Path) -> None:
    run_dir = _seed_video_run(tmp_path, "vid-sec-01")

    # Forged reviewer identity rejected
    for bad_actor in ("bot:auto", "user:", "human:   ", "system"):
        with pytest.raises(PermissionError):
            record_video_human_review(
                run_dir,
                reviewer=bad_actor,
                visual_decision="approved",
                listening_decision="approved",
            )

    record_video_human_review(run_dir, reviewer="human:reviewer1", visual_decision="approved", listening_decision="approved")

    # Two-thread concurrent packaging without corruption or leftover tmp files
    results: list[dict] = []
    errors: list[Exception] = []

    def _worker() -> None:
        try:
            results.append(build_video_product_package(run_dir, require_human_approval=True))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    t1 = threading.Thread(target=_worker)
    t2 = threading.Thread(target=_worker)
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)
    assert not errors
    assert len(results) == 2
    assert list(run_dir.glob("*.tmp.zip")) == []
    ver = verify_video_product_package(run_dir / "product_package.zip")
    assert ver["ok"] is True

    # TOCTOU tampering during packaging
    def _tamper_hook() -> None:
        exec_p = run_dir / "wan21_execution.json"
        obj = json.loads(exec_p.read_text(encoding="utf-8"))
        obj["workflow_sha256"] = "f" * 64
        exec_p.write_text(json.dumps(obj), encoding="utf-8")

    with pytest.raises(ValueError, match="TOCTOU_DETECTED"):
        build_video_product_package(run_dir, require_human_approval=True, _before_commit_hook=_tamper_hook)
    assert list(run_dir.glob("*.tmp.zip")) == []

    # ZIP path traversal, absolute path, duplicate member, and missing manifest -> ZERO files extracted
    for label, members in [
        ("traversal", [("../escape.txt", b"evil"), ("media/final.mp4", b"x")]),
        ("abs_posix", [("/etc/passwd", b"evil"), ("media/final.mp4", b"x")]),
        ("abs_win", [("C:\\evil.txt", b"evil"), ("media/final.mp4", b"x")]),
        ("duplicate", [("media/final.mp4", b"good"), ("media/final.mp4", b"evil")]),
        ("missing_manifest", [("media/final.mp4", b"only-mp4")]),
    ]:
        bad_zip = tmp_path / f"bad_{label}.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            for arc, payload in members:
                zf.writestr(arc, payload)
        ext_dir = tmp_path / f"ext_{label}"
        ext_dir.mkdir(parents=True, exist_ok=True)
        res = verify_video_product_package(bad_zip, extract_dir=ext_dir)
        assert res["ok"] is False
        assert res.get("extracted_any_file") is False
        assert list(ext_dir.rglob("*")) == [], f"must not extract any file on {label}"


def test_dashboard_http_video_download_and_stale_provenance_409(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from muse.status_api import create_status_server

    ws = tmp_path / "e2e-ws"
    for sub in ("tasks", "progress", "capabilities", "improvements", "commander"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    video_root = ws / "data" / "one_click_video"
    run_dir = _seed_video_run(video_root, "vid-http-01")

    server, resolved_token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        improvement_db=ws / "data" / "improvements" / "muse.sqlite3",
        port=0,
    )
    port = int(server.server_address[1])
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _get(path: str) -> tuple[int, bytes]:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            headers={"Authorization": f"Bearer {resolved_token}"},
        )
        try:
            with opener.open(req, timeout=10) as resp:
                return int(resp.status), resp.read()
        except urllib.error.HTTPError as err:
            return int(err.code), err.read()

    try:
        # Unapproved -> blocked (409 or 404 before zip built)
        c0, _ = _get("/api/v1/commander/video-media?plan_id=vid-http-01&artifact=package&download=1")
        assert c0 in (404, 409)

        # Approve + build final package -> HTTP 200 with exact ZIP SHA-256 parity
        record_video_human_review(run_dir, reviewer="user:qa_lead", visual_decision="approved", listening_decision="approved")
        pkg = build_video_product_package(run_dir, require_human_approval=True)
        c1, body1 = _get("/api/v1/commander/video-media?plan_id=vid-http-01&artifact=package&download=1")
        assert c1 == 200
        assert _sha256_bytes(body1) == pkg["zip_sha256"]

        # Mutate workflow_sha256 -> stale ZIP blocked with HTTP 409
        exec_p = run_dir / "wan21_execution.json"
        obj = json.loads(exec_p.read_text(encoding="utf-8"))
        obj["workflow_sha256"] = "d" * 64
        exec_p.write_text(json.dumps(obj), encoding="utf-8")
        c2, _ = _get("/api/v1/commander/video-media?plan_id=vid-http-01&artifact=package&download=1")
        assert c2 == 409
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=5)


def test_omega_auto_governance_and_debt_ceiling_regression() -> None:
    assert DEBT_CEILING == 2
    root = Path(__file__).resolve().parents[1]
    omega_src = (root / "src" / "muse" / "omega_api.py").read_text(encoding="utf-8")
    reg_src = (root / "src" / "muse" / "entrypoint_registry.py").read_text(encoding="utf-8")
    cmd_src = (root / "src" / "muse" / "commander_routes.py").read_text(encoding="utf-8")
    audit = audit_omega_post_routes(
        omega_src,
        registry_source=reg_src,
        commander_routes_source=cmd_src,
    )
    assert audit["ok"] is True
    assert len(audit["actual_routes"]) == 10
    assert audit["problems"] == []
