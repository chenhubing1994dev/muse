"""Live HTTP Sidecar API tests for real video/VRAM telemetry and Commander single-shot rework."""
from __future__ import annotations

import json
import math
import struct
import threading
import urllib.error
import urllib.request
import wave
from pathlib import Path

from muse.one_click_video import (
    evaluate_wan21_generation_tier,
    run_one_click_video_via_commander,
)
from muse.status_api import create_status_server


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


def _http_json(url: str, *, method: str = "GET", token: str | None = None, body: dict | None = None) -> tuple[int, dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_wan21_generation_tier_policy_bounds() -> None:
    s0 = evaluate_wan21_generation_tier(12 * 1024**3, target_frames=1)
    assert s0["tier"] == "S0"
    assert s0["vae_node"] == "VAEDecode"
    assert s0["hardware_verified_on_host"] is True
    assert s0["admitted"] is True

    s2 = evaluate_wan21_generation_tier(12 * 1024**3, target_frames=9)
    assert s2["tier"] == "S2"
    assert s2["vae_node"] == "VAEDecodeTiled"
    assert s2["hardware_verified_on_host"] is False
    assert s2["admitted"] is True

    low_vram = evaluate_wan21_generation_tier(4 * 1024**3, target_frames=17)
    assert low_vram["tier"] == "S3"
    assert low_vram["admitted"] is False
    assert "below S3 floor" in str(low_vram["reason"])


def test_live_http_video_telemetry_and_single_shot_rework_roundtrip(tmp_path: Path) -> None:
    ws = tmp_path / "api-video-ws"
    ws.mkdir(parents=True, exist_ok=True)
    token = "test-video-telemetry-token-1234567890abcdef"

    # Produce a real 3-shot baseline video in this isolated workspace
    base = run_one_click_video_via_commander(
        ws,
        topic="API Rework Baseline",
        platform="bilibili",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        approved_by="user:api-owner",
    )
    assert base["ok"] is True
    plan_id = base["plan_id"]

    import inspect
    sig = inspect.signature(create_status_server)
    cand = {
        "database": ws / "data" / "tasks" / "muse.sqlite3",
        "task_db": ws / "data" / "tasks" / "muse.sqlite3",
        "tasks_db": ws / "data" / "tasks" / "muse.sqlite3",
        "progress_db": ws / "data" / "progress" / "muse.sqlite3",
        "capability_db": ws / "data" / "capabilities" / "muse.sqlite3",
        "bind_host": "127.0.0.1",
        "port": 0,
        "token": token,
        "auth_token": token,
        "workspace_root": ws,
        "products_dir": ws / "data" / "products",
        "products_root": ws / "data" / "products",
    }
    created = create_status_server(**{k: v for k, v in cand.items() if k in sig.parameters})
    server = created[0] if isinstance(created, tuple) else created
    if isinstance(created, tuple) and len(created) > 1 and isinstance(created[1], str) and created[1]:
        token = created[1]
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base_url = f"http://127.0.0.1:{port}"

        # 1. Unauthenticated request must fail closed (401)
        code, _ = _http_json(f"{base_url}/api/v1/commander/video-telemetry")
        assert code == 401

        # 2. Authenticated telemetry returns real probe + runs without leaking host paths
        code, payload = _http_json(f"{base_url}/api/v1/commander/video-telemetry", token=token)
        assert code == 200
        tel = payload["telemetry"]
        assert "comfyui" in tel and "wan21_tiers" in tel and "video_runs" in tel
        assert any(r["plan_id"] == plan_id for r in tel["video_runs"])
        raw_text = json.dumps(tel)
        assert str(ws) not in raw_text

        # 3. Single-shot rework rejects non-human actor (403)
        code, _ = _http_json(
            f"{base_url}/api/v1/commander/video-rework",
            method="POST",
            token=token,
            body={
                "plan_id": plan_id,
                "scene_id": "scene_core",
                "revision_reason": "Agent attempt",
                "approved_by": "agent:unauthorized",
                "confirmation": "REWORK-VIDEO-SHOT",
            },
        )
        assert code == 403

        # 4. Authenticated human single-shot rework succeeds via MuseCommander
        code, rw = _http_json(
            f"{base_url}/api/v1/commander/video-rework",
            method="POST",
            token=token,
            body={
                "plan_id": plan_id,
                "scene_id": "scene_core",
                "revision_reason": "Dashboard selective rework test",
                "revision_prompt": "Updated high-contrast scene_core",
                "shot_source": "pil",
                "approved_by": "user:api-owner",
                "confirmation": "REWORK-VIDEO-SHOT",
            },
        )
        assert code == 200, f"Unexpected rework response: {code} {rw}"
        rec = rw["rework"]["record"]
        assert rec["version"] == 1
        assert rec["scene_id"] == "scene_core"
        assert rec["full_decode_rc"] == 0
        assert rec["new_final_mp4"] == "final_v1.mp4"  # path redacted
        assert rec["original_final_mp4"] == "final.mp4"  # path redacted

        # 5. Subsequent telemetry GET reflects persisted rework version
        code, payload2 = _http_json(f"{base_url}/api/v1/commander/video-telemetry", token=token)
        assert code == 200
        run_entry = next(r for r in payload2["telemetry"]["video_runs"] if r["plan_id"] == plan_id)
        assert len(run_entry["rework_versions"]) == 1
        assert run_entry["rework_versions"][0]["scene_id"] == "scene_core"
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=5)
