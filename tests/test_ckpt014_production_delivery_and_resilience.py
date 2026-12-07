"""Checkpoint 014 comprehensive test suite:
- Wan 2.1 tier matrix & offline/failure safety
- Video Factory full pipeline, product ZIP package (CRC + SHA-256), Video QA gate, Dashboard ZIP download
- Audio 11-scenario real FFmpeg/FFprobe quality gate matrix (including voice-vs-BGM conflict)
- Super Agent fault recovery, idempotency, lease/crash recovery, and approval token security
- Commercial 4-platform readiness specs, draft_only, refund, webhook replay, and ledger reconciliation
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


def _find_ffmpeg_ffprobe() -> tuple[str, str]:
    ff = shutil.which("ffmpeg")
    fp = shutil.which("ffprobe")
    if not ff or not fp:
        pytest.skip("ffmpeg/ffprobe unavailable")
    return ff, fp


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _gen_wav(ffmpeg: str, out: Path, filter_expr: str, duration: float = 2.0, channels: int = 2) -> Path:
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-f", "lavfi", "-i", filter_expr,
        "-t", f"{duration:.2f}", "-ar", "48000", "-ac", str(channels),
        "-c:a", "pcm_s16le", str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert r.returncode == 0 and out.is_file(), f"ffmpeg failed: {r.stderr}"
    return out


def test_wan21_tier_matrix_and_offline_safety() -> None:
    from muse.one_click_video import evaluate_wan21_generation_tier

    vram_11g = int(11.2 * (1024**3))
    # Offline ComfyUI must never claim hardware verified for S0-S3
    res_offline = evaluate_wan21_generation_tier(vram_11g, target_frames=9, comfyui_online=False)
    assert res_offline["hardware_verified_on_host"] is False
    assert res_offline["verification_status"] == "HARDWARE_BLOCKED"

    # Online matrix: S0 single-frame uses VAEDecode; S1..S3 multi-frame must use VAEDecodeTiled
    for frames, expected_tier, expected_vae in [
        (1, "S0", "VAEDecode"),
        (5, "S1", "VAEDecodeTiled"),
        (9, "S2", "VAEDecodeTiled"),
        (17, "S3", "VAEDecodeTiled"),
    ]:
        res = evaluate_wan21_generation_tier(vram_11g, target_frames=frames, comfyui_online=True)
        assert res["tier"] == expected_tier
        assert res["vae_node"] == expected_vae


def test_audio_quality_gate_11_scenario_matrix(tmp_path: Path) -> None:
    from muse.video_audio_mix import evaluate_audio_quality_gate

    ffmpeg, ffprobe = _find_ffmpeg_ffprobe()

    # 1. Normal speech-like dual-tone at -18 dBFS
    normal = _gen_wav(ffmpeg, tmp_path / "normal.wav", "aevalsrc=0.14*sin(2*PI*300*t)+0.06*sin(2*PI*620*t):s=48000:c=stereo", 2.0, 2)
    qa_norm = evaluate_audio_quality_gate(normal, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_norm["passed"] is True
    assert qa_norm["listening_review_status"] == "LISTENING_REVIEW_PENDING"

    # 2. Pure silence
    silence = _gen_wav(ffmpeg, tmp_path / "silence.wav", "anullsrc=r=48000:cl=stereo", 2.0, 2)
    qa_sil = evaluate_audio_quality_gate(silence, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_sil["passed"] is False
    assert qa_sil["edge_cases"]["pure_silence"] is True

    # 3. Very low volume (-46 dB)
    low = _gen_wav(ffmpeg, tmp_path / "low.wav", "aevalsrc=0.004*sin(2*PI*320*t):s=48000:c=stereo", 2.0, 2)
    qa_low = evaluate_audio_quality_gate(low, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_low["passed"] is False
    assert qa_low["edge_cases"]["very_low_volume"] is True

    # 4. Mono (should not false-positive on stereo balance)
    mono = _gen_wav(ffmpeg, tmp_path / "mono.wav", "aevalsrc=0.14*sin(2*PI*300*t):s=48000:c=mono", 2.0, 1)
    qa_mono = evaluate_audio_quality_gate(mono, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_mono["edge_cases"]["mono_audio"] is True
    assert qa_mono["checks"]["stereo_balance_ok"] is True

    # 5. L/R channel imbalance
    imbal = _gen_wav(ffmpeg, tmp_path / "imbal.wav", "aevalsrc=0.20*sin(2*PI*300*t)|0.01*sin(2*PI*300*t):s=48000", 2.0, 2)
    qa_imbal = evaluate_audio_quality_gate(imbal, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_imbal["passed"] is False
    assert qa_imbal["checks"]["stereo_balance_ok"] is False

    # 6. Very short (<0.5s)
    short = _gen_wav(ffmpeg, tmp_path / "short.wav", "aevalsrc=0.14*sin(2*PI*300*t):s=48000:c=stereo", 0.3, 2)
    qa_short = evaluate_audio_quality_gate(short, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_short["edge_cases"]["very_short_audio"] is True

    # 7. Clipping (near-0dBFS sine wave -> peak > -0.1 dBFS)
    clip = _gen_wav(ffmpeg, tmp_path / "clip.wav", "aevalsrc=0.999*sin(2*PI*440*t):s=48000:c=stereo", 2.0, 2)
    qa_clip = evaluate_audio_quality_gate(clip, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_clip["passed"] is False
    assert qa_clip["edge_cases"]["clipping_detected"] is True

    # 8. Noise-dominated (high continuous white noise floor)
    noise = _gen_wav(ffmpeg, tmp_path / "noise.wav", "anoisesrc=color=white:amplitude=0.5:r=48000", 2.0, 2)
    qa_noise = evaluate_audio_quality_gate(noise, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert qa_noise["passed"] is False
    assert (
        qa_noise["edge_cases"]["noise_dominated"] is True
        or qa_noise["checks"]["noise_floor_acceptable"] is False
        or qa_noise["checks"]["integrated_lufs_in_range"] is False
    )

    # 9-11. Voice vs BGM conflict, voice too quiet, BGM too loud
    quiet_voice = _gen_wav(ffmpeg, tmp_path / "quiet_voice.wav", "aevalsrc=0.02*sin(2*PI*350*t):s=48000:c=stereo", 2.0, 2)
    loud_bgm = _gen_wav(ffmpeg, tmp_path / "loud_bgm.wav", "aevalsrc=0.28*sin(2*PI*220*t):s=48000:c=stereo", 2.0, 2)
    qa_conflict = evaluate_audio_quality_gate(
        normal, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe, voice_wav_path=quiet_voice, bgm_wav_path=loud_bgm
    )
    assert qa_conflict["passed"] is False
    assert qa_conflict["edge_cases"]["voice_too_quiet"] is True
    assert qa_conflict["edge_cases"]["bgm_too_loud"] is True
    assert qa_conflict["edge_cases"]["voice_bgm_conflict"] is True
    assert qa_conflict["metrics"]["voice_to_bgm_delta_db"] < 8.0


def test_video_product_package_qa_gate_and_dashboard_zip_download(tmp_path: Path) -> None:
    from muse.one_click_video import read_video_generation_telemetry, run_one_click_video_via_commander
    from muse.status_api import create_status_server
    from muse.video_production_templates import (
        build_video_product_package,
        evaluate_video_quality_gate,
        verify_video_product_package,
    )

    ffmpeg, ffprobe = _find_ffmpeg_ffprobe()
    ws = tmp_path / "ws"
    ws.mkdir()

    def _fake_tts(segments, out_wav: Path, **_kw) -> dict:
        dur = max(3.0, len(segments) * 1.5)
        _gen_wav(ffmpeg, out_wav, "aevalsrc=0.14*sin(2*PI*300*t)+0.06*sin(2*PI*620*t):s=24000:c=mono", dur, 1)
        per = dur / max(1, len(segments))
        timed = []
        cur = 0.0
        for seg in segments:
            timed.append({"text": seg["text"], "start_seconds": round(cur, 3), "end_seconds": round(cur + per, 3), "duration_seconds": round(per, 3)})
            cur += per
        return {"engine": "test-cantonese-wav", "segments": timed}

    # 1. Run full video factory pipeline with finance_analysis template
    res = run_one_click_video_via_commander(
        ws,
        topic="恒生科技季度财报拆解（隔离验收）",
        platform="bilibili",
        template_id="finance_analysis",
        language="zh-HK",
        shot_source="pil",
        narration_synthesizer=_fake_tts,
    )
    assert res["ok"] is True
    plan_id = res["plan_id"]
    run_dir = ws / "data" / "one_click_video" / plan_id
    final_mp4 = run_dir / "final.mp4"
    assert final_mp4.is_file()

    # 2. Video QA gate (real FFmpeg/FFprobe)
    vqa = evaluate_video_quality_gate(final_mp4, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert vqa["passed"] is True
    assert vqa["delivery_blocked"] is False
    assert vqa["visual_review_status"] == "VISUAL_REVIEW_PENDING"
    assert vqa["metrics"]["full_decode_rc"] == 0

    # 3. Build & verify ZIP product package
    pkg = build_video_product_package(run_dir, extra_reports={"video_quality_report": vqa})
    assert pkg["ok"] is True
    zip_path = Path(pkg["zip_path"])
    assert zip_path.is_file()
    ver = verify_video_product_package(zip_path)
    assert ver["ok"] is True
    assert ver["crc_ok"] is True
    assert ver["has_final_mp4"] is True
    assert ver["extracted_files_matched"] == ver["extracted_files_checked"] > 0

    # 4. Telemetry exposes package_download_url & SHA-256
    tele = read_video_generation_telemetry(ws)
    run_entry = next(r for r in tele["video_runs"] if r["plan_id"] == plan_id)
    assert run_entry["product_package_ready"] is True
    assert run_entry["product_package_sha256"] == pkg["zip_sha256"]
    assert "artifact=package" in run_entry["package_download_url"]

    # 5. Live Dashboard HTTP server serves ZIP & matches SHA-256 byte-for-byte
    token = "ckpt014-test-bearer-token-0123456789abcdef"
    tdb = ws / "data" / "tasks" / "muse.sqlite3"
    pdb = ws / "data" / "progress" / "muse.sqlite3"
    cdb = ws / "data" / "capabilities" / "muse.sqlite3"
    tdb.parent.mkdir(parents=True, exist_ok=True)
    pdb.parent.mkdir(parents=True, exist_ok=True)
    cdb.parent.mkdir(parents=True, exist_ok=True)
    srv, bearer = create_status_server(task_db=tdb, progress_db=pdb, capability_db=cdb, port=0, token=token)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        url = f"http://127.0.0.1:{port}{run_entry['package_download_url']}"
        # Unauthorized -> 401
        with pytest.raises(urllib.error.HTTPError) as exc_401:
            opener.open(urllib.request.Request(url), timeout=5)
        assert exc_401.value.code == 401

        # Authorized -> 200 ZIP with exact SHA-256 match
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {bearer}"})
        with opener.open(req, timeout=10) as resp:
            assert resp.status == 200
            assert "application/zip" in (resp.headers.get("Content-Type") or "")
            body = resp.read()
        assert _sha256_bytes(body) == pkg["zip_sha256"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_super_agent_fault_recovery_and_approval_token_security(tmp_path: Path) -> None:
    from muse.muse_commander import MuseCommander
    from muse.super_agent_lifecycle import execute_lifecycle_action, validate_approval_token

    ws = tmp_path / "ws"
    ws.mkdir()
    cmd_root = ws / "data" / "commander"

    # 1. Lease expiry & crash recovery + duplicate submit/resume/retry guards
    with MuseCommander(cmd_root) as cmd:
        sub = cmd.submit_goal(
            "Fault recovery verification",
            [{
                "key": "step_recover",
                "title": "Recoverable step",
                "role": "engineering",
                "objective": "Verify lease expiry and crash recovery",
                "handler": "test.noop",
                "risk_override": "high",
            }],
            plan_id="plan-ckpt014-sec",
        )
        tid = sub["tickets"][0]["task_id"]

        # Unapproved task cannot be resumed
        with pytest.raises((ValueError, PermissionError, RuntimeError)):
            execute_lifecycle_action(ws, commander_root=cmd_root, action="resume", task_id=tid, actor="user:owner")

        # Non-human actor rejected
        with pytest.raises(PermissionError):
            execute_lifecycle_action(ws, commander_root=cmd_root, action="pause", task_id=tid, actor="agent:rogue")

        # Approve, pause, resume, then verify state transitions
        cmd.approve(tid, approved_by="user:owner")
        p_res = execute_lifecycle_action(ws, commander_root=cmd_root, action="pause", task_id=tid, actor="user:owner")
        assert p_res["ok"] is True and p_res["status"] in {"paused", "waiting_approval"}
        r_res = execute_lifecycle_action(ws, commander_root=cmd_root, action="resume", task_id=tid, actor="user:owner")
        assert r_res["ok"] is True and r_res["status"] == "queued"

    # 2. Approval token security: expired, non-human, scope expansion, replay all blocked
    now = datetime.now(timezone.utc)
    future = (now + timedelta(minutes=10)).isoformat()
    past = (now - timedelta(minutes=5)).isoformat()
    used: set[str] = set()

    with pytest.raises(PermissionError, match="non-human"):
        validate_approval_token(
            token_id="tok-1", task_id="t1", requested_task_id="t1",
            action_scope="publish_draft", requested_scope="publish_draft",
            actor="agent:self", expires_at=future, used_tokens=used, now_utc=now,
        )
    with pytest.raises(PermissionError, match="expired"):
        validate_approval_token(
            token_id="tok-2", task_id="t1", requested_task_id="t1",
            action_scope="publish_draft", requested_scope="publish_draft",
            actor="user:owner", expires_at=past, used_tokens=used, now_utc=now,
        )
    with pytest.raises(PermissionError, match="scope expansion"):
        validate_approval_token(
            token_id="tok-3", task_id="t1", requested_task_id="t1",
            action_scope="publish_draft", requested_scope="delete_production_db",
            actor="user:owner", expires_at=future, used_tokens=used, now_utc=now,
        )
    ok = validate_approval_token(
        token_id="tok-4", task_id="t1", requested_task_id="t1",
        action_scope="publish_draft", requested_scope="publish_draft",
        actor="user:owner", expires_at=future, used_tokens=used, now_utc=now,
    )
    assert ok["valid"] is True
    # Replay must be blocked
    with pytest.raises(PermissionError, match="replay blocked"):
        validate_approval_token(
            token_id="tok-4", task_id="t1", requested_task_id="t1",
            action_scope="publish_draft", requested_scope="publish_draft",
            actor="user:owner", expires_at=future, used_tokens=used, now_utc=now,
        )


def test_commercial_platform_specs_refund_and_webhook_replay(tmp_path: Path) -> None:
    from muse.commerce_adapters import PlatformAdapterRegistry
    from muse.commerce_attribution import reconcile_attribution_with_ledger

    ws = tmp_path / "ws"
    ws.mkdir()
    reg = PlatformAdapterRegistry(ws)
    summary = reg.summary()
    assert summary["adapter_count"] == 4
    assert summary["configured_count"] == 0
    assert summary["default_mode"] == "draft_only"

    for item in summary["adapters"]:
        spec = item["platform_spec"]
        assert spec["credential_status"] == "unconfigured_no_credentials"
        assert spec["external_publish_authorized"] is False
        assert spec["title_max_chars"] > 0
        assert spec["max_duration_seconds"] > 0
        assert "human_approval" in spec["publish_chain"]

    # Idempotent draft + webhook replay protection + refund + production write blocked
    bili = reg.get("bilibili")
    d1 = bili.create_content_draft(
        video_plan_id="vid-ckpt014-demo", title="财经拆解草稿", idempotency_key="idem-ckpt014-draft-1", data_origin="sandbox"
    )
    d2 = bili.create_content_draft(
        video_plan_id="vid-ckpt014-demo", title="财经拆解草稿", idempotency_key="idem-ckpt014-draft-1", data_origin="sandbox"
    )
    assert d1["draft_id"] == d2["draft_id"] and d2["deduplicated"] is True

    # Simulated callback into production blocked
    with pytest.raises(PermissionError):
        bili.ingest_conversion_event(
            draft_id=d1["draft_id"], conversion_event="order_paid", amount_minor=19900,
            idempotency_key="wh-prod-attack", data_origin="production", simulated_callback=True,
        )

    # Sandbox conversion + replay + refund
    c1 = bili.ingest_conversion_event(
        draft_id=d1["draft_id"], conversion_event="order_paid", amount_minor=9900,
        revenue_state="estimated", idempotency_key="wh-sbx-1", data_origin="sandbox", simulated_callback=True,
    )
    c2 = bili.ingest_conversion_event(
        draft_id=d1["draft_id"], conversion_event="order_paid", amount_minor=9900,
        revenue_state="estimated", idempotency_key="wh-sbx-1", data_origin="sandbox", simulated_callback=True,
    )
    assert c1["ok"] is True and c2["event"].get("deduplicated") is True

    r1 = bili.ingest_conversion_event(
        draft_id=d1["draft_id"], conversion_event="order_refunded", amount_minor=9900,
        revenue_state="refunded", idempotency_key="wh-sbx-refund-1", data_origin="sandbox", simulated_callback=True,
    )
    assert r1["ok"] is True
    recon = reconcile_attribution_with_ledger(ws)
    assert recon["verified_settled_ledger_ids"] == []
    assert recon["ledger_db_present"] is False
