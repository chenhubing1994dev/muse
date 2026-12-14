"""Comprehensive verification suite for Muse's Unified Fascon v1.0.0 Native Core.

Covers all 5 fused pillars:
1. Complete 7-kernel Audio/Video DSP Suite (including pure-Fascon soft-knee `shape_and_encode_pcm16`)
2. True-SoA `#[fast_math]` Timeline Frame Telemetry Arena (`@frames[65536]`)
3. Compile-Time Verified 7-Stage `seq` Pipeline State Machine + ABA-Proof Generation-Tagged
   Priority Scheduler (`@jobs[4096]`) + `O(1)` Bulk-Release `bump_arena` DAG Validator
4. Constant-Time & Post-Quantum Cryptography (FIPS 202 SHA3-256 / SHAKE256,
   RFC 8439 ChaCha20-Poly1305 AEAD Secret Vault, NIST FIPS 204 ML-DSA-65 Provenance)
5. Muse Service & Loopback HTTP API Integration (`/api/v1/fascon/*`)
"""
from __future__ import annotations

import base64
import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from muse.fascon_api import handle_fascon_get, handle_fascon_post
from muse.fascon_core import (
    CHACHA_NONCE_BYTES,
    CHACHA_TAG_BYTES,
    MLDSA65_PK_BYTES,
    MLDSA65_SIG_BYTES,
    MLDSA65_SK_BYTES,
    FasconFrameTelemetry,
    FasconPipelineScheduler,
    FasconPqcCrypto,
    fascon_core_info,
    shape_and_encode_pcm16_fascon,
)
from muse import native_dsp

pytestmark = pytest.mark.skipif(
    not fascon_core_info().get("available", False),
    reason="muse_fascon_core native shared library not built on this host",
)


def test_fascon_core_info_and_abi():
    info = fascon_core_info()
    assert info["available"] is True
    assert info["engine"] == "fascon-1.0.0-unified-core"
    assert info["abi_version"] >= 10003
    assert info["core_lib"] and info["core_lib"].endswith(
        ("muse_fascon_core.dll", "libmuse_fascon_core.so", "libmuse_fascon_core.dylib")
    )
    assert all(info["pillars"].values())


def test_pillar1_shape_and_encode_pcm16_parity(monkeypatch):
    rng = np.random.default_rng(202612)
    sr = 24000
    # Construct a realistic speech waveform with leading/trailing silence and hot peaks (> soft_knee)
    t = np.arange(sr * 2, dtype=np.float64) / sr
    core = 0.75 * np.sin(2.0 * np.pi * 220.0 * t) + 0.45 * np.sin(2.0 * np.pi * 660.0 * t)
    core += rng.normal(0.0, 0.08, size=core.shape)
    sig64 = np.concatenate([np.zeros(1200), core, np.zeros(1600)]).astype(np.float64)
    sig32 = sig64.astype(np.float32)

    params = dict(
        silence_threshold=0.0020,
        lead_pad_ms=28,
        tail_pad_ms=48,
        target_rms_dbfs=-16.0,
        gain_db=3.5,
        soft_knee=0.72,
        ceiling=0.89,
        fade_in_ms=10,
        fade_out_ms=14,
    )

    fascon_bytes_64 = shape_and_encode_pcm16_fascon(sig64, sr, **params)
    fascon_bytes_32 = shape_and_encode_pcm16_fascon(sig32, sr, **params)
    assert fascon_bytes_64 is not None and len(fascon_bytes_64) > 0
    assert fascon_bytes_32 is not None and len(fascon_bytes_32) > 0

    monkeypatch.setenv("MUSE_DSP_BACKEND", "rust")
    rust_bytes_64 = native_dsp.shape_and_encode_pcm16_fast(sig64, sr, **params)
    rust_bytes_32 = native_dsp.shape_and_encode_pcm16_fast(sig32, sr, **params)

    arr_f64 = np.frombuffer(fascon_bytes_64, dtype="<i2")
    arr_f32 = np.frombuffer(fascon_bytes_32, dtype="<i2")
    if rust_bytes_64 is not None and rust_bytes_32 is not None:
        arr_r64 = np.frombuffer(rust_bytes_64, dtype="<i2")
        arr_r32 = np.frombuffer(rust_bytes_32, dtype="<i2")
        assert arr_f64.shape == arr_r64.shape
        assert arr_f32.shape == arr_r32.shape
        assert int(np.max(np.abs(arr_f64.astype(np.int32) - arr_r64.astype(np.int32)))) == 0
        assert int(np.max(np.abs(arr_f32.astype(np.int32) - arr_r32.astype(np.int32)))) == 0
    else:
        # Cross-platform CI without separate Rust muse_native_dsp crate: verify against pure-Python oracle
        from muse.cosyvoice_tts import shape_and_encode_pcm16 as py_shape_and_encode_pcm16

        monkeypatch.setenv("MUSE_DSP_BACKEND", "python")
        py_bytes_64 = py_shape_and_encode_pcm16(sig64.tolist(), sr, **params)
        py_bytes_32 = py_shape_and_encode_pcm16(sig32.tolist(), sr, **params)
        arr_p64 = np.frombuffer(py_bytes_64, dtype="<i2")
        arr_p32 = np.frombuffer(py_bytes_32, dtype="<i2")
        assert arr_f64.shape == arr_p64.shape
        assert arr_f32.shape == arr_p32.shape
        assert int(np.max(np.abs(arr_f64.astype(np.int32) - arr_p64.astype(np.int32)))) <= 1
        assert int(np.max(np.abs(arr_f32.astype(np.int32) - arr_p32.astype(np.int32)))) <= 1


def test_pillar2_true_soa_telemetry_arena():
    n = 4096
    rms = np.linspace(0.01, 1.0, n, dtype=np.float64)
    motion = np.linspace(0.0, 25.0, n, dtype=np.float64)
    pitch = np.full(n, 210.0, dtype=np.float32)
    flags = np.zeros(n, dtype=np.uint32)
    flags[0::2] = FasconFrameTelemetry.FLAG_SPEECH
    flags[1::16] = FasconFrameTelemetry.FLAG_CUT
    motion[17] = 99.5

    loaded = FasconFrameTelemetry.load(rms, motion, pitch, flags)
    assert loaded == n
    s0 = FasconFrameTelemetry.summary()
    assert s0["frames"] == n
    assert s0["speech_count"] == int(np.sum(flags == FasconFrameTelemetry.FLAG_SPEECH))
    assert s0["cut_count"] == int(np.sum(flags == FasconFrameTelemetry.FLAG_CUT))
    assert s0["total_energy"] == pytest.approx(float(np.sum(rms)), rel=1e-11)
    assert s0["speech_energy"] == pytest.approx(float(np.sum(rms[flags == 1])), rel=1e-11)
    assert s0["peak_motion"] == pytest.approx(99.5, abs=1e-12)

    FasconFrameTelemetry.boost_speech_energy(0.25)
    FasconFrameTelemetry.reset_cut_motion(1.0)
    s1 = FasconFrameTelemetry.summary()
    assert s1["speech_energy"] == pytest.approx(s0["speech_energy"] + 0.25 * s0["speech_count"], rel=1e-11)
    assert s1["peak_motion"] == pytest.approx(25.0, abs=1e-9)


def test_pillar3_seq_pipeline_state_machine_and_aba_safety():
    FasconPipelineScheduler.clear()
    assert FasconPipelineScheduler.summary()["live_jobs"] == 0

    # 1. Submit 3 jobs with distinct vruntimes; True-SoA pick_next_queued picks min vruntime
    h_slow = FasconPipelineScheduler.submit(101, priority=4, initial_vruntime=4000)
    h_fast = FasconPipelineScheduler.submit(102, priority=1, initial_vruntime=500)
    h_mid = FasconPipelineScheduler.submit(103, priority=2, initial_vruntime=2000)
    assert FasconPipelineScheduler.pick_next_queued() == h_fast

    # 2. Walk h_fast through all 7 compile-time verified `seq` stages
    expected_stages = [
        ("SCRIPT_READY", 15, False, "RUNNING"),
        ("VOICE_SYNTH", 30, False, "RUNNING"),
        ("STORYBOARD", 45, False, "RUNNING"),
        ("KEYFRAMES", 62, False, "RUNNING"),
        ("VIDEO_RENDER", 78, False, "RUNNING"),
        ("AUDIO_MASTER", 92, False, "RUNNING"),
        ("EXPORT_DONE", 100, True, "DONE"),
    ]
    for stage, pct, is_done, state in expected_stages:
        res = FasconPipelineScheduler.advance(h_fast, "advance")
        assert res["ok"] is True
        assert res["stale_id"] is False
        assert res["done"] is is_done
        assert res["job"]["stage"] == stage
        assert res["job"]["progress_pct"] == pct
        assert res["job"]["state"] == state

    # 3. Masked Column RMW vruntime charge affects RUNNING jobs ONLY
    FasconPipelineScheduler.advance(h_mid, "advance")  # now RUNNING (vr=2000)
    FasconPipelineScheduler.charge_running_vruntime(750)
    assert FasconPipelineScheduler.inspect(h_mid)["vruntime"] == 2750
    assert FasconPipelineScheduler.inspect(h_slow)["vruntime"] == 4000  # still QUEUED

    # 4. Pause / Resume / Fail transitions
    FasconPipelineScheduler.advance(h_mid, "pause")
    assert FasconPipelineScheduler.inspect(h_mid)["state"] == "PAUSED"
    FasconPipelineScheduler.advance(h_mid, "resume")
    assert FasconPipelineScheduler.inspect(h_mid)["state"] == "RUNNING"
    fail_res = FasconPipelineScheduler.advance(h_mid, "fail")
    assert fail_res["ok"] is True and fail_res["done"] is True
    assert fail_res["job"]["state"] == "FAILED"
    assert fail_res["job"]["error_code"] == 101

    # 5. ABA Generation-Tag Proof: free h_fast, allocate a new job into the same slot,
    #    and verify stale handle h_fast is rejected cleanly by every operation
    old_slot = FasconPipelineScheduler.inspect(h_fast)["slot_index"]
    old_gen = FasconPipelineScheduler.inspect(h_fast)["generation"]
    assert FasconPipelineScheduler.free(h_fast) is True
    assert FasconPipelineScheduler.free(h_fast) is False  # double-free rejected

    h_reused = FasconPipelineScheduler.submit(999, priority=1, initial_vruntime=100)
    new_info = FasconPipelineScheduler.inspect(h_reused)
    assert new_info["slot_index"] == old_slot
    assert new_info["generation"] == old_gen + 1
    assert h_reused != h_fast

    assert FasconPipelineScheduler.inspect(h_fast) is None
    stale_adv = FasconPipelineScheduler.advance(h_fast, "advance")
    assert stale_adv["ok"] is False and stale_adv["stale_id"] is True
    assert FasconPipelineScheduler.set_frames_done(h_fast, 42) is False
    # New occupant of the slot is completely unharmed
    assert FasconPipelineScheduler.inspect(h_reused)["ext_id"] == 999
    assert FasconPipelineScheduler.inspect(h_reused)["frames_done"] == 0

    # 6. `bump_arena @dag_scratch` O(1) bulk-release DAG validation & cycle detection
    # 7-node diamond Muse One-Click Video pipeline graph:
    # 0(script) -> 1(voice), 2(storyboard); 1->4(mix), 2->3(keyframes)->5(video)->6(export), 4->6
    edges = [(0, 1), (0, 2), (2, 3), (1, 4), (3, 5), (5, 6), (4, 6)]
    dag_ok = FasconPipelineScheduler.validate_dag(7, edges)
    assert dag_ok["valid"] is True
    assert dag_ok["max_depth"] == 5

    dag_cycle = FasconPipelineScheduler.validate_dag(4, [(0, 1), (1, 2), (2, 3), (3, 1)])
    assert dag_cycle["valid"] is False
    assert dag_cycle["reason"] == "cycle_detected"

    # Run 500 consecutive DAG validations (500 * 7 = 3500 allocs >> 256 slot capacity)
    # proving Fascon's O(1) call-region bump reset frees every time with zero leaks
    for _ in range(500):
        res = FasconPipelineScheduler.validate_dag(7, edges)
        assert res["valid"] is True and res["max_depth"] == 5


def test_pillar4_pqc_crypto_sha3_chacha_mldsa65():
    # 1. FIPS 202 SHA3-256 & SHAKE256 exact parity with Python OpenSSL/hashlib
    for payload in [b"", b"abc", b"Muse Fascon v1.0.0 Native Core", bytes(range(256)) * 256]:
        assert FasconPqcCrypto.sha3_256(payload) == hashlib.sha3_256(payload).digest()
        assert FasconPqcCrypto.shake256_32(payload) == hashlib.shake_256(payload).digest(32)
    # NIST FIPS 202 known-answer test for "abc"
    assert FasconPqcCrypto.sha3_256_hex(b"abc") == (
        "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"
    )

    # 2. CSPRNG produces non-zero distinct entropy
    r1 = FasconPqcCrypto.random_bytes(32)
    r2 = FasconPqcCrypto.random_bytes(32)
    assert len(r1) == 32 and r1 != r2 and r1 != b"\x00" * 32

    # 3. RFC 8439 ChaCha20-Poly1305 AEAD secret vault + tamper rejection
    key = FasconPqcCrypto.derive_key(b"muse-local-vault-master-passphrase")
    aad = b"muse:vault:api-key:v1"
    secret = b"muse-vault-fixture-token-9876543210"
    nonce, ct, tag = FasconPqcCrypto.chacha20_poly1305_seal(key, secret, aad=aad)
    assert len(nonce) == CHACHA_NONCE_BYTES
    assert len(tag) == CHACHA_TAG_BYTES
    assert ct != secret
    opened = FasconPqcCrypto.chacha20_poly1305_open(key, nonce, ct, tag, aad=aad)
    assert opened == secret

    # Any 1-bit tamper in ciphertext, tag, nonce, or AAD MUST fail
    bad_ct = bytes([ct[0] ^ 1]) + ct[1:]
    with pytest.raises(ValueError, match="authentication tag mismatch"):
        FasconPqcCrypto.chacha20_poly1305_open(key, nonce, bad_ct, tag, aad=aad)
    bad_tag = bytes([tag[0] ^ 1]) + tag[1:]
    with pytest.raises(ValueError, match="authentication tag mismatch"):
        FasconPqcCrypto.chacha20_poly1305_open(key, nonce, ct, bad_tag, aad=aad)
    with pytest.raises(ValueError, match="authentication tag mismatch"):
        FasconPqcCrypto.chacha20_poly1305_open(key, nonce, ct, tag, aad=b"wrong-aad")

    # 4. NIST FIPS 204 ML-DSA-65 Post-Quantum Digital Signatures + Muse Provenance
    pk, sk = FasconPqcCrypto.mldsa65_keygen()
    assert len(pk) == MLDSA65_PK_BYTES
    assert len(sk) == MLDSA65_SK_BYTES

    msg = b"Muse One-Click Video Final Master MP4 SHA3 Manifest"
    sig = FasconPqcCrypto.mldsa65_sign(sk, msg)
    assert len(sig) == MLDSA65_SIG_BYTES
    assert FasconPqcCrypto.mldsa65_verify(pk, msg, sig) is True
    assert FasconPqcCrypto.mldsa65_verify(pk, msg + b"!", sig) is False
    assert FasconPqcCrypto.mldsa65_verify(pk, msg, sig, context=b"wrong-context") is False
    bad_sig = bytes([sig[0] ^ 1]) + sig[1:]
    assert FasconPqcCrypto.mldsa65_verify(pk, msg, bad_sig) is False

    # High-level Muse artifact provenance manifest
    video_blob = b"FAKE-MP4-HEADER-" + (b"\x42\x99" * 4096)
    manifest = FasconPqcCrypto.sign_artifact_provenance(
        sk, video_blob, metadata={"project": "muse", "pipeline": "one_click_video", "fps": 24}
    )
    assert FasconPqcCrypto.verify_artifact_provenance(pk, video_blob, manifest) is True
    assert FasconPqcCrypto.verify_artifact_provenance(pk, video_blob + b"\x00", manifest) is False
    tampered_manifest = {**manifest, "metadata": {"project": "muse", "pipeline": "tampered", "fps": 24}}
    assert FasconPqcCrypto.verify_artifact_provenance(pk, video_blob, tampered_manifest) is False


def test_pillar5_fascon_http_api_routes():
    FasconPipelineScheduler.clear()

    # GET /api/v1/fascon/status
    st, body = handle_fascon_get("/api/v1/fascon/status")
    assert st == 200
    assert body["available"] is True
    assert body["abi_version"] >= 10003

    # POST /api/v1/fascon/scheduler/submit -> pick -> advance -> free
    st, sub = handle_fascon_post(
        "/api/v1/fascon/scheduler/submit",
        json.dumps({"ext_id": 77, "priority": 1, "initial_vruntime": 250}).encode(),
    )
    assert st == 200
    handle = sub["handle"]

    st, picked = handle_fascon_post("/api/v1/fascon/scheduler/pick", json.dumps({"mode": "queued"}).encode())
    assert st == 200 and picked["handle"] == handle

    st, adv = handle_fascon_post(
        "/api/v1/fascon/scheduler/advance",
        json.dumps({"handle": handle, "signal": "advance"}).encode(),
    )
    assert st == 200 and adv["job"]["stage"] == "SCRIPT_READY"

    st, dag = handle_fascon_post(
        "/api/v1/fascon/scheduler/dag-validate",
        json.dumps({"node_count": 4, "edges": [[0, 1], [1, 2], [2, 3]]}).encode(),
    )
    assert st == 200 and dag["dag"]["valid"] is True and dag["dag"]["max_depth"] == 4

    st, freed = handle_fascon_post("/api/v1/fascon/scheduler/free", json.dumps({"handle": handle}).encode())
    assert st == 200 and freed["freed"] is True

    # Stale handle via HTTP returns 409 Conflict with stale_id=True
    st, stale = handle_fascon_post(
        "/api/v1/fascon/scheduler/advance",
        json.dumps({"handle": handle, "signal": "advance"}).encode(),
    )
    assert st == 409 and stale["stale_id"] is True

    # POST /api/v1/fascon/telemetry/analyze
    st, tel = handle_fascon_post(
        "/api/v1/fascon/telemetry/analyze",
        json.dumps({
            "rms_energy": [0.1, 0.2, 0.3, 0.4],
            "motion_score": [1.0, 5.0, 2.0, 3.0],
            "flags": [1, 2, 1, 0],
            "boost_speech_energy": 0.5,
        }).encode(),
    )
    assert st == 200 and tel["loaded"] == 4
    assert tel["telemetry"]["speech_energy"] == pytest.approx(0.1 + 0.3 + 1.0, rel=1e-9)

    # POST /api/v1/fascon/crypto/sha3 + vault/seal + vault/open
    st, h = handle_fascon_post("/api/v1/fascon/crypto/sha3", json.dumps({"text": "abc"}).encode())
    assert st == 200 and h["digest_hex"].startswith("3a985da74fe225b2")

    st, sealed = handle_fascon_post(
        "/api/v1/fascon/crypto/vault/seal",
        json.dumps({"passphrase": "muse-vault-test", "plaintext": "secret-payload", "aad": "ctx1"}).encode(),
    )
    assert st == 200
    st, opened = handle_fascon_post(
        "/api/v1/fascon/crypto/vault/open",
        json.dumps({
            "passphrase": "muse-vault-test",
            "nonce_hex": sealed["nonce_hex"],
            "ciphertext_b64": sealed["ciphertext_b64"],
            "tag_hex": sealed["tag_hex"],
            "aad": "ctx1",
        }).encode(),
    )
    assert st == 200 and opened["plaintext_utf8"] == "secret-payload"

    # POST /api/v1/fascon/crypto/mldsa/keygen + sign + verify
    st, kp = handle_fascon_post("/api/v1/fascon/crypto/mldsa/keygen", b"{}")
    assert st == 200 and kp["public_key_bytes"] == MLDSA65_PK_BYTES
    st, signed = handle_fascon_post(
        "/api/v1/fascon/crypto/mldsa/sign",
        json.dumps({"secret_key_b64": kp["secret_key_b64"], "message": "muse-asset-v1"}).encode(),
    )
    assert st == 200 and signed["signature_bytes"] == MLDSA65_SIG_BYTES
    st, ver = handle_fascon_post(
        "/api/v1/fascon/crypto/mldsa/verify",
        json.dumps({
            "public_key_b64": kp["public_key_b64"],
            "message": "muse-asset-v1",
            "signature_b64": signed["signature_b64"],
        }).encode(),
    )
    assert st == 200 and ver["valid"] is True

    # Verify status_readonly_routes & status_domain_routes mount hooks
    from muse import status_domain_routes, status_readonly_routes

    sent: list[tuple[int, dict]] = []
    fake_handler = SimpleNamespace(_send=lambda code, payload: sent.append((code, payload)))
    handled_get = status_readonly_routes.dispatch_readonly_get(
        fake_handler,
        SimpleNamespace(path="/api/v1/fascon/status", query=""),
        workspace_root=None,
        task_path=None,
        progress_path=None,
        capability_path=None,
        improvement_path=None,
        knowledge_path=None,
        agent_path=None,
        initiatives_path=None,
        reports_path=None,
        products_path=None,
        daemon=None,
        pipeline=None,
        discover_media_tools=lambda: None,
        inspect_video_engines=lambda **_kw: {},
        _commander_planner_readiness=lambda: {},
    )
    assert handled_get is True and sent[-1][0] == 200 and sent[-1][1]["available"] is True

    handled_post = status_domain_routes.dispatch_domain_prefix_post(
        fake_handler,
        SimpleNamespace(path="/api/v1/fascon/crypto/sha3", query=""),
        read_bounded_json_bytes_fn=lambda _h, _cap: json.dumps({"text": "abc"}).encode(),
        max_genesis_api_body_bytes=65536,
        handle_genesis_dashboard_fn=None,
        genesis_state_dir=None,
        genesis_control_state=None,
        workspace_root=None,
        control_context=None,
    )
    assert handled_post is True and sent[-1][0] == 200 and sent[-1][1]["digest_hex"].startswith("3a985da7")
