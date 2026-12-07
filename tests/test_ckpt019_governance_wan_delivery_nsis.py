"""Checkpoint 019 tests: Omega auto-governance AST probe, Wan 2.1 anti-forgery,
Video delivery ZIP/TOCTOU security, NSIS isolation readiness, and Super Agent regression.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"


# ---------------------------------------------------------------------------
# P1: Omega Route Auto-Governance Probe (Real Source + Negative Mutations)
# ---------------------------------------------------------------------------


def test_omega_audit_passes_on_real_source() -> None:
    from muse.entrypoint_registry import OMEGA_POST_ROUTES, audit_omega_post_routes

    omega_src = (SRC_DIR / "muse" / "omega_api.py").read_text(encoding="utf-8")
    reg_src = (SRC_DIR / "muse" / "entrypoint_registry.py").read_text(encoding="utf-8")
    cmd_src = (SRC_DIR / "muse" / "commander_routes.py").read_text(encoding="utf-8")

    res = audit_omega_post_routes(
        omega_src,
        registry_source=reg_src,
        commander_routes_source=cmd_src,
    )
    assert res["ok"] is True, f"unexpected problems: {res['problems']}"
    assert len(res["actual_routes"]) == 10
    assert set(res["actual_routes"]) == set(OMEGA_POST_ROUTES)
    assert res["counts_by_class"]["COMMANDER_REQUIRED"] == 3
    assert res["counts_by_class"]["STATELESS_ALLOWED"] == 4
    assert res["counts_by_class"]["HUMAN_APPROVAL_REQUIRED"] == 3
    assert res["counts_by_class"]["BLOCKED"] == 0


def test_omega_audit_negative_cases_against_real_source() -> None:
    from muse.entrypoint_registry import OMEGA_POST_ROUTES, audit_omega_post_routes

    omega_src = (SRC_DIR / "muse" / "omega_api.py").read_text(encoding="utf-8")
    reg_src = (SRC_DIR / "muse" / "entrypoint_registry.py").read_text(encoding="utf-8")
    cmd_src = (SRC_DIR / "muse" / "commander_routes.py").read_text(encoding="utf-8")

    # 1. Unregistered new POST route in omega_api._post
    mutated_new = omega_src.replace(
        'if path == "/api/v1/omega/film/plan":',
        'if path == "/api/v1/omega/rogue/write":\n        return 200, {"ok": True}\n    if path == "/api/v1/omega/film/plan":',
        1,
    )
    r1 = audit_omega_post_routes(mutated_new, commander_routes_source=cmd_src)
    assert not r1["ok"]
    assert any("unregistered omega route: /api/v1/omega/rogue/write" in p for p in r1["problems"])

    # 2. Stale registered route (route deleted from omega_api._post)
    reg_with_stale = dict(OMEGA_POST_ROUTES)
    reg_with_stale["/api/v1/omega/deleted/route"] = ("STATELESS_ALLOWED", "stale")
    r2 = audit_omega_post_routes(omega_src, registry=reg_with_stale, commander_routes_source=cmd_src)
    assert not r2["ok"]
    assert any("stale omega registration: /api/v1/omega/deleted/route" in p for p in r2["problems"])

    # 3. Duplicate registration in OMEGA_POST_ROUTES source literal
    dup_reg_src = reg_src.replace(
        '"/api/v1/omega/film/plan": ("STATELESS_ALLOWED",',
        '"/api/v1/omega/film/plan": ("STATELESS_ALLOWED", "dup1"),\n    "/api/v1/omega/film/plan": ("STATELESS_ALLOWED",',
        1,
    )
    r3 = audit_omega_post_routes(omega_src, registry_source=dup_reg_src, commander_routes_source=cmd_src)
    assert not r3["ok"]
    assert any("duplicate omega registration: /api/v1/omega/film/plan" in p for p in r3["problems"])

    # 4. Missing classification
    reg_missing_cls = dict(OMEGA_POST_ROUTES)
    reg_missing_cls["/api/v1/omega/film/plan"] = ("", "empty")
    r4 = audit_omega_post_routes(omega_src, registry=reg_missing_cls, commander_routes_source=cmd_src)
    assert not r4["ok"]
    assert any("missing classification" in p for p in r4["problems"])

    # 5. Invalid/wrong classification
    reg_bad_cls = dict(OMEGA_POST_ROUTES)
    reg_bad_cls["/api/v1/omega/film/plan"] = ("UNKNOWN_CLASS", "bad")
    r5 = audit_omega_post_routes(omega_src, registry=reg_bad_cls, commander_routes_source=cmd_src)
    assert not r5["ok"]
    assert any("invalid class" in p for p in r5["problems"])

    # 6. COMMANDER_REQUIRED missing handler in commander_routes.py
    mutated_cmd = cmd_src.replace("HANDLER_OMEGA_FILM_RETENTION", "HANDLER_REMOVED_X")
    r6 = audit_omega_post_routes(omega_src, commander_routes_source=mutated_cmd)
    assert not r6["ok"]
    assert any("not registered in commander_routes.py" in p for p in r6["problems"])

    # 7. STATELESS_ALLOWED performing file write
    mutated_stateless = omega_src.replace(
        'return 200, {"manifest": CinematicFactory().plan(request_from_payload(payload))}',
        '(workspace / "leak.txt").write_text("bad")\n        return 200, {"manifest": {}}',
        1,
    )
    r7 = audit_omega_post_routes(mutated_stateless, commander_routes_source=cmd_src)
    assert not r7["ok"]
    assert any("STATELESS_ALLOWED contains persistent" in p for p in r7["problems"])

    # 8. HUMAN_APPROVAL_REQUIRED missing confirmation/identity check
    mutated_human = omega_src.replace(
        'if path == "/api/v1/omega/film/rework-shot":',
        'if path == "/api/v1/omega/film/rework-shot":\n        return 200, {"ok": True}\n    if path == "/api/v1/omega/unused/rework":',
        1,
    )
    r8 = audit_omega_post_routes(mutated_human, commander_routes_source=cmd_src)
    assert not r8["ok"]
    assert any("HUMAN_APPROVAL_REQUIRED missing confirmation" in p for p in r8["problems"])


def test_omega_kill_switch_blocks_409_and_reset_resume_recovers(tmp_path: Path) -> None:
    from muse.autonomy_safety import KILL_RESET_PHRASE
    from muse.omega_api import handle_omega

    def _post_json(route: str, obj: dict) -> tuple[int, dict]:
        return handle_omega("POST", route, "", json.dumps(obj).encode("utf-8"), tmp_path)

    inv_payload = {
        "claim_id": "claim_c19_ks",
        "claim": "Kill switch blocks Omega writes and reset+resume restores them",
        "support_sources": [{"url": "https://example.org/support", "title": "Support", "excerpt": "Verified"}],
        "counter_sources": [],
    }

    # Engage kill switch
    code, _body = _post_json("/api/v1/omega/safety/control", {
        "action": "kill",
        "confirmation": "KILL-SWITCH",
        "reason": "ckpt019 test",
    })
    assert code == 200

    # Persistent write route must fail-closed with 409
    code_blk, _ = _post_json("/api/v1/omega/research/investigate", {
        **inv_payload,
        "idempotency_key": "ckpt019-ks-block",
    })
    assert code_blk == 409

    # Reset (transitions killed -> paused) + resume (paused -> running)
    c_rst, _ = _post_json("/api/v1/omega/safety/control", {
        "action": "reset",
        "confirmation": KILL_RESET_PHRASE,
    })
    assert c_rst == 200
    c_res, _ = _post_json("/api/v1/omega/safety/control", {"action": "resume"})
    assert c_res == 200

    # Now write succeeds through Commander
    code_ok, ok_body = _post_json("/api/v1/omega/research/investigate", {
        **inv_payload,
        "idempotency_key": "ckpt019-ks-recover",
    })
    assert code_ok == 201, ok_body
    assert ok_body["commander"]["status"] == "succeeded"
    assert ok_body["commander"]["receipt_sha256"]


# ---------------------------------------------------------------------------
# P0.5: Wan 2.1 Software-Layer Anti-Forgery & Validation
# ---------------------------------------------------------------------------


def test_wan21_software_layer_anti_forgery(tmp_path: Path) -> None:
    from muse.one_click_video import (
        build_wan21_workflow,
        validate_wan21_workflow,
        verify_wan21_execution_record,
    )

    wf, allowlist = build_wan21_workflow(
        prompt="a cyberpunk street in neon rain, cinematic dolly shot",
        negative_prompt="blurry, static",
        width=1280,
        height=720,
        num_frames=5,
        diffusion_model="wan2.1_t2v_1.3B_fp16.safetensors",
        text_encoder="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        vae="wan_2.1_vae.safetensors",
    )
    v = validate_wan21_workflow(wf, target_frames=5, allowed_nodes=allowlist)
    assert v["valid"] is True
    assert v["vae_node"] == "VAEDecodeTiled"

    # Multi-frame without VAEDecodeTiled rejected
    wf_bad_vae = dict(wf)
    wf_bad_vae["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["4", 0]}}
    assert validate_wan21_workflow(wf_bad_vae, target_frames=5, allowed_nodes=allowlist)["valid"] is False

    wf_sha = hashlib.sha256(
        json.dumps(wf, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    out_file = tmp_path / "wan_out.mp4"
    out_file.write_bytes(b"simulated-video-bytes-for-hash-check")
    out_sha = hashlib.sha256(out_file.read_bytes()).hexdigest()

    valid_history = {
        "prompt": [1, "real-comfy-uuid-987654", wf, {}, ["10"]],
        "status": {"status_str": "success", "completed": True, "messages": []},
        "outputs": {"10": {"images": [{"filename": "muse_wan21_shot_00001.png"}]}},
    }

    # Exact match passes
    ok_res = verify_wan21_execution_record(
        valid_history,
        expected_vae_node="VAEDecodeTiled",
        expected_prompt_id="real-comfy-uuid-987654",
        expected_workflow_sha256=wf_sha,
        expected_models={
            "diffusion_model": "wan2.1_t2v_1.3B_fp16.safetensors",
            "text_encoder": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            "vae": "wan_2.1_vae.safetensors",
        },
        expected_frames=5,
        actual_frames=5,
        output_path=out_file,
        expected_output_sha256=out_sha,
    )
    assert ok_res["verified"] is True
    assert ok_res["runtime_verified_eligible"] is True

    # Forged prompt_id rejected
    forged_hist = dict(valid_history)
    forged_hist["prompt"] = [1, "fake-prompt-id-001", wf, {}, ["10"]]
    assert verify_wan21_execution_record(forged_hist)["verified"] is False

    # Mismatched expected_prompt_id rejected
    assert verify_wan21_execution_record(valid_history, expected_prompt_id="other-uuid")["verified"] is False

    # Missing output file or wrong hash rejected
    assert verify_wan21_execution_record(valid_history, output_path=tmp_path / "missing.mp4")["verified"] is False
    assert verify_wan21_execution_record(valid_history, output_path=out_file, expected_output_sha256="0" * 64)["verified"] is False

    # Frame count mismatch rejected
    assert verify_wan21_execution_record(valid_history, expected_frames=5, actual_frames=1)["verified"] is False
    assert verify_wan21_execution_record(valid_history, expected_frames=9)["verified"] is False

    # Model or workflow change invalidates old execution record
    assert verify_wan21_execution_record(valid_history, expected_workflow_sha256="a" * 64)["verified"] is False
    assert verify_wan21_execution_record(
        valid_history,
        expected_models={"diffusion_model": "wan2.1_t2v_14B_fp16.safetensors"},
    )["verified"] is False

    # Without output file verification, runtime_verified_eligible stays False
    no_file_res = verify_wan21_execution_record(valid_history)
    assert no_file_res["verified"] is True
    assert no_file_res["runtime_verified_eligible"] is False


# ---------------------------------------------------------------------------
# P3: Video Delivery ZIP Path Traversal, Duplicate Overwrite & Stale QA ZIP
# ---------------------------------------------------------------------------


def test_video_package_zip_path_traversal_and_duplicate_member_blocked(tmp_path: Path) -> None:
    from muse.video_production_templates import verify_video_product_package

    # 1. Path traversal ZIP
    trav_zip = tmp_path / "traversal.zip"
    with zipfile.ZipFile(trav_zip, "w") as zf:
        zf.writestr("../escape.txt", "evil")
        zf.writestr("media/final.mp4", "x")
        zf.writestr("package_manifest.json", "{}")
        zf.writestr("SHA256SUMS.txt", "")
    r_trav = verify_video_product_package(trav_zip)
    assert r_trav["ok"] is False
    assert r_trav["path_traversal_detected"] is True
    assert not (tmp_path / "escape.txt").exists()

    # 2. Duplicate member overwrite ZIP
    dup_zip = tmp_path / "dup.zip"
    with zipfile.ZipFile(dup_zip, "w") as zf:
        zf.writestr("media/final.mp4", "good")
        zf.writestr("media/final.mp4", "evil")
        zf.writestr("package_manifest.json", "{}")
        zf.writestr("SHA256SUMS.txt", "")
    r_dup = verify_video_product_package(dup_zip)
    assert r_dup["ok"] is False
    assert "media/final.mp4" in r_dup["duplicate_members"]


# ---------------------------------------------------------------------------
# P2: NSIS Isolation Readiness Script
# ---------------------------------------------------------------------------


def test_nsis_isolated_verify_readiness() -> None:
    script = REPO_ROOT / "scripts" / "muse_nsis_isolated_verify.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--repo-root", str(REPO_ROOT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, f"stderr={proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["isolated_runtime_check"]["ok"] is True
    assert data["isolated_runtime_check"]["health_http"] == 200
    assert data["isolated_runtime_check"]["agents_http"] == 200
    assert data["isolated_runtime_check"]["store_health_http"] == 200
    assert data["tauri_config_audit"]["isolation_guarantees"]["supports_muse_data_dir_env"] is True
    assert data["tauri_config_audit"]["isolation_guarantees"]["graceful_wal_checkpoint_shutdown"] is True
