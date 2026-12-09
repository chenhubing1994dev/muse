"""Regression tests for video-produce async SSE progress streaming, Last-Event-ID resume,
polling fallback, cache-hit telemetry, and VideoProductBuilder.verify_path integrity.
"""
from __future__ import annotations

import inspect
import json
import math
import struct
import threading
import time
import unittest.mock
import urllib.error
import urllib.request
import wave
from pathlib import Path

from muse.commander_api import (
    append_video_produce_event,
    complete_video_produce_task,
    get_video_produce_task_state,
    handle_commander,
    iter_video_produce_sse_frames,
    register_video_produce_task,
)
from muse.one_click_video import run_one_click_video_via_commander
from muse.status_api import create_status_server
from muse.video_product_builder import VideoProductBuilder


def _synth_wav(_segments, out_wav: Path, **_kwargs) -> dict:
    sr = 24000
    dur = 2.4
    n = int(sr * dur)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            val = int(6500 * math.sin(2 * math.pi * 260.0 * (i / sr)))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return {"audio_path": str(out_wav), "duration_seconds": dur, "sample_rate": sr, "engine": "test_wav"}


def _http_req(
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    body: dict | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 120.0,
) -> tuple[int, dict[str, str], bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = dict(extra_headers or {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def _parse_sse_frames(raw_bytes: bytes) -> tuple[list[dict], int]:
    text = raw_bytes.decode("utf-8", errors="replace")
    frames: list[dict] = []
    heartbeats = 0
    for block in text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        if block.startswith(":"):
            heartbeats += 1
            continue
        ev_id = None
        ev_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("id:"):
                ev_id = int(line.split(":", 1)[1].strip())
            elif line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            frames.append({
                "id": ev_id,
                "event": ev_name,
                "data": json.loads("\n".join(data_lines)),
            })
    return frames, heartbeats


def test_one_click_video_progress_callback_stages_and_verify_path(tmp_path: Path) -> None:
    """progress_callback emits all 6 structured stages monotonically and verify_path passes 100%."""
    ws = tmp_path / "ws"
    ws.mkdir()
    events: list[dict] = []
    outcome = run_one_click_video_via_commander(
        ws,
        topic="SSE 进度回调与哈希校验回归测试",
        platform="douyin",
        language="zh-HK",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        enable_cache=True,
        progress_callback=events.append,
    )
    assert outcome["ok"] is True, f"pipeline failed: {outcome}"

    # Verify structured keys on every event
    required_keys = {"stage", "percent", "message", "elapsed_seconds", "cache_hit"}
    for ev in events:
        assert required_keys.issubset(ev.keys()), f"missing keys in {ev}"
        assert isinstance(ev["percent"], int) and 0 <= ev["percent"] <= 100
        assert isinstance(ev["elapsed_seconds"], (int, float)) and ev["elapsed_seconds"] >= 0
        assert isinstance(ev["cache_hit"], bool)

    stages = [ev["stage"] for ev in events]
    assert stages[0] == "plan_script"
    assert "synthesize_tts" in stages
    assert "render_scenes" in stages
    assert "compose_and_mix" in stages
    assert "package_product" in stages
    assert stages[-1] == "verify_and_done"

    # Verify expected percentages and monotonic progress
    percents = [ev["percent"] for ev in events]
    assert percents == sorted(percents), f"non-monotonic percents: {percents}"
    assert events[0]["percent"] == 10
    assert next(ev["percent"] for ev in events if ev["stage"] == "synthesize_tts") == 25
    render_percents = [ev["percent"] for ev in events if ev["stage"] == "render_scenes"]
    assert len(render_percents) >= 2 and render_percents[-1] == 55
    assert next(ev["percent"] for ev in events if ev["stage"] == "compose_and_mix") == 80
    assert next(ev["percent"] for ev in events if ev["stage"] == "package_product") == 92
    assert events[-1]["percent"] == 100

    # Iron Law 4: VideoProductBuilder.verify_path MUST pass 100%
    products_root = ws / "data" / "products"
    manifest = VideoProductBuilder.verify_path(
        products_root,
        outcome["product"]["initiative_id"],
        outcome["product"]["version_id"],
    )
    assert manifest["kind"] == "video_creator"

    # Second run hits local content-hash cache and reports cache_hit=True
    events_cached: list[dict] = []
    outcome2 = run_one_click_video_via_commander(
        ws,
        topic="SSE 进度回调与哈希校验回归测试",
        platform="douyin",
        language="zh-HK",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        enable_cache=True,
        progress_callback=events_cached.append,
    )
    assert outcome2["ok"] is True
    assert any(ev["stage"] == "render_scenes" and ev["cache_hit"] is True for ev in events_cached)
    assert any(ev["stage"] == "compose_and_mix" and ev["cache_hit"] is True for ev in events_cached)
    VideoProductBuilder.verify_path(
        products_root,
        outcome2["product"]["initiative_id"],
        outcome2["product"]["version_id"],
    )


def test_sse_last_event_id_resume_heartbeat_and_error_terminal() -> None:
    """iter_video_produce_sse_frames supports Last-Event-ID replay, keep-alive heartbeat, and error termination."""
    task_id = "vid-sse-unit-01"
    register_video_produce_task(task_id)
    append_video_produce_event(task_id, {"stage": "plan_script", "percent": 10, "message": "s1", "cache_hit": False})
    append_video_produce_event(task_id, {"stage": "synthesize_tts", "percent": 25, "message": "s2", "cache_hit": False})

    def _finish_later() -> None:
        time.sleep(0.18)
        append_video_produce_event(task_id, {"stage": "render_scenes", "percent": 55, "message": "s3", "cache_hit": True})
        complete_video_produce_task(task_id, ok=False, error="simulated_failure")

    t = threading.Thread(target=_finish_later, daemon=True)
    t.start()

    # Resume after id=1 -> must skip id=1, emit id=2, emit at least one heartbeat, then id=3 and terminal error
    raw = b"".join(
        iter_video_produce_sse_frames(
            task_id,
            last_event_id=1,
            heartbeat_interval=0.06,
            max_duration=5.0,
        )
    )
    t.join(timeout=3.0)

    frames, heartbeats = _parse_sse_frames(raw)
    assert heartbeats >= 1, "expected at least one SSE keep-alive heartbeat"
    ids = [f["id"] for f in frames]
    assert ids == [2, 3, 4], f"unexpected resumed event ids: {ids}"
    assert frames[0]["event"] == "progress" and frames[0]["data"]["stage"] == "synthesize_tts"
    assert frames[1]["event"] == "progress" and frames[1]["data"]["cache_hit"] is True
    assert frames[2]["event"] == "error" and frames[2]["data"]["error"] == "simulated_failure"

    snap = get_video_produce_task_state(task_id)
    assert snap is not None and snap["status"] == "error"


def test_http_async_video_produce_sse_and_polling_fallback_e2e(tmp_path: Path) -> None:
    """Full HTTP E2E: POST video-produce(async=true) -> GET /api/video-produce/{id}/events SSE + polling fallback + verify_path."""
    ws = tmp_path / "ws"
    ws.mkdir()
    token = "t" * 40
    sig = inspect.signature(create_status_server)
    cand = {
        "host": "127.0.0.1",
        "port": 0,
        "token": token,
        "auth_token": token,
        "workspace_root": ws,
        "products_dir": ws / "data" / "products",
        "products_root": ws / "data" / "products",
        "task_db": ws / "data" / "tasks" / "muse.sqlite3",
        "progress_db": ws / "data" / "progress" / "muse.sqlite3",
        "capability_db": ws / "data" / "capability" / "muse.sqlite3",
    }
    created = create_status_server(**{k: v for k, v in cand.items() if k in sig.parameters})
    server = created[0] if isinstance(created, tuple) else created
    if isinstance(created, tuple) and len(created) > 1 and isinstance(created[1], str) and created[1]:
        token = created[1]
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with unittest.mock.patch(
            "muse.one_click_video.synthesize_cantonese_segment_payload_with_runtime",
            side_effect=_synth_wav,
        ), unittest.mock.patch(
            "muse.one_click_video.preflight_cantonese_tts_runtime",
            return_value={"status": "ready"},
        ):
            status, _hdrs, raw = _http_req(
                f"{base}/api/v1/commander/video-produce",
                method="POST",
                token=token,
                body={
                    "topic": "HTTP SSE 端到端异步出片验证",
                    "platform": "douyin",
                    "language": "zh-HK",
                    "shot_source": "pil",
                    "approved_by": "user:e2e-tester",
                    "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
                    "async": True,
                },
            )
            assert status == 202, f"expected 202 Accepted, got {status}: {raw!r}"
            accepted = json.loads(raw.decode("utf-8"))
            assert accepted["accepted"] is True
            assert accepted["sole_scheduler"] == "MuseCommander"
            task_id = accepted["task_id"]
            assert accepted["events_url"] == f"/api/video-produce/{task_id}/events"

            # Unauthenticated SSE must be rejected with 401
            unauth_status, _, _ = _http_req(f"{base}/api/video-produce/{task_id}/events")
            assert unauth_status == 401

            # Native EventSource auth via query access_token over loopback
            sse_status, sse_hdrs, sse_raw = _http_req(
                f"{base}/api/video-produce/{task_id}/events?access_token={token}&heartbeat_seconds=1.0",
                method="GET",
                timeout=180.0,
            )
            assert sse_status == 200
            ct = next((v for k, v in sse_hdrs.items() if k.lower() == "content-type"), "")
            assert ct.lower().startswith("text/event-stream"), f"unexpected content-type: {ct}"

            frames, _hb = _parse_sse_frames(sse_raw)
            assert len(frames) >= 6, f"expected >= 6 SSE frames, got {len(frames)}"
            assert frames[-1]["event"] == "done"
            prod = frames[-1]["data"]["production"]
            assert prod["ok"] is True
            assert prod["plan_id"] == task_id
            assert prod["video_sha256"]

            # Last-Event-ID resume against completed task returns only missed tail events
            second_last_id = frames[-2]["id"]
            resume_status, _, resume_raw = _http_req(
                f"{base}/api/video-produce/{task_id}/events",
                method="GET",
                token=token,
                extra_headers={"Last-Event-ID": str(second_last_id)},
            )
            assert resume_status == 200
            resumed_frames, _ = _parse_sse_frames(resume_raw)
            assert len(resumed_frames) == 1
            assert resumed_frames[0]["event"] == "done"
            assert resumed_frames[0]["id"] == frames[-1]["id"]

            # Polling fallback endpoints return full task snapshot
            poll_status, _, poll_raw = _http_req(
                f"{base}/api/v1/commander/video-produce/{task_id}",
                token=token,
            )
            assert poll_status == 200
            poll_body = json.loads(poll_raw.decode("utf-8"))
            assert poll_body["task"]["status"] == "done"
            assert poll_body["task"]["percent"] == 100
            assert poll_body["task"]["production"]["plan_id"] == task_id

            # Alias polling endpoint /api/video-produce/{task_id} also works
            alias_status, _, alias_raw = _http_req(
                f"{base}/api/video-produce/{task_id}",
                token=token,
            )
            assert alias_status == 200
            assert json.loads(alias_raw.decode("utf-8"))["task"]["task_id"] == task_id

            # Iron Law 4: Verify product directory hash manifest
            init_id = prod["initiative_id"]
            ver_id = prod["version_id"]
            manifest = VideoProductBuilder.verify_path(ws / "data" / "products", init_id, ver_id)
            assert manifest["kind"] == "video_creator"
    finally:
        server.shutdown()
        server.server_close()


def test_sync_video_produce_backward_compatible(tmp_path: Path) -> None:
    """Omitting async flag preserves 100% synchronous HTTP 201 behavior."""
    ws = tmp_path / "ws"
    ws.mkdir()
    with unittest.mock.patch(
        "muse.one_click_video.synthesize_cantonese_segment_payload_with_runtime",
        side_effect=_synth_wav,
    ), unittest.mock.patch(
        "muse.one_click_video.preflight_cantonese_tts_runtime",
        return_value={"status": "ready"},
    ):
        status, body = handle_commander(
            "POST",
            "/api/v1/commander/video-produce",
            json.dumps({
                "topic": "同步向后兼容验证",
                "platform": "douyin",
                "language": "zh-HK",
                "shot_source": "pil",
                "approved_by": "user:sync-tester",
                "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
            }).encode("utf-8"),
            ws,
        )
    assert status == 201, f"expected 201, got {status}: {body}"
    assert body["production"]["ok"] is True
    VideoProductBuilder.verify_path(
        ws / "data" / "products",
        body["production"]["initiative_id"],
        body["production"]["version_id"],
    )
