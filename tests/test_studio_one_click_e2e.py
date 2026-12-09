"""End-to-end verification of StudioView -> commander_api -> one_click_video -> status_products playback/download."""
from __future__ import annotations

import hashlib
import inspect
import io
import json
import math
import struct
import threading
import unittest.mock
import urllib.error
import urllib.request
import wave
import zipfile
from pathlib import Path

from muse.commander_api import handle_commander
from muse.one_click_video import run_one_click_video_via_commander
from muse.status_api import create_status_server
from muse.video_product_builder import VideoProductBuilder


def _synth_wav(_segments, out_wav: Path, **_kwargs) -> dict:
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
            val = int(6500 * math.sin(2 * math.pi * 240.0 * (i / sr)))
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
        with opener.open(req, timeout=180) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def test_commander_video_produce_validates_new_l2_parameters(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    base = {
        "topic": "参数校验测试",
        "approved_by": "user:tester",
        "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
    }
    status, body = handle_commander(
        "POST",
        "/api/v1/commander/video-produce",
        json.dumps({**base, "color_grade": "invalid_lut"}).encode("utf-8"),
        ws,
    )
    assert status == 400
    assert "color_grade" in body["error"]

    status, body = handle_commander(
        "POST",
        "/api/v1/commander/video-produce",
        json.dumps({**base, "camera_easing": "warp_speed"}).encode("utf-8"),
        ws,
    )
    assert status == 400
    assert "camera_easing" in body["error"]


def test_one_click_graceful_fallback_when_ass_and_nle_fail(tmp_path: Path) -> None:
    """Even if high-level ASS or NLE sidecar builders raise, MP4 + ZIP delivery still succeeds 100%."""
    ws = tmp_path / "ws"
    ws.mkdir()
    with (
        unittest.mock.patch(
            "muse.video_hyperfusion_engine.build_cinematic_ass_subtitles",
            side_effect=RuntimeError("simulated ass failure"),
        ),
        unittest.mock.patch(
            "muse.video_hyperfusion_engine.build_opentimelineio_document",
            side_effect=RuntimeError("simulated otio failure"),
        ),
    ):
        outcome = run_one_click_video_via_commander(
            ws,
            topic="降级韧性验证：高阶特效异常不阻断成片",
            platform="douyin",
            language="zh-HK",
            shot_source="pil",
            burn_ass_subtitles=True,
            narration_synthesizer=_synth_wav,
        )

    assert outcome["ok"] is True, f"expected ok=True even under ASS/NLE failure, got: {outcome}"
    prod = outcome["product"]
    qa = outcome["qa"]
    assert qa["passed"] is True
    assert qa["duration_seconds"] is not None and qa["duration_seconds"] > 1.0
    assert prod["nle_interchange"]["ass_subtitles_path"] is None
    assert prod["nle_interchange"]["warnings"], "expected fallback warning recorded"

    verified = VideoProductBuilder.verify_path(
        ws / "data" / "products",
        prod["initiative_id"],
        prod["version_id"],
    )
    assert verified.get("ok", verified.get("verified", True)) is True
    manifest_path = ws / "data" / "products" / prod["initiative_id"] / prod["version_id"] / "manifest.json"
    manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_doc["product_kind"] == "video_creator"
    assert manifest_doc["video_metadata"]["width"] == 1080
    assert manifest_doc["video_metadata"]["height"] == 1920
    assert manifest_doc["video_metadata"]["duration_seconds"] > 1.0


def test_studio_one_click_full_http_e2e_play_and_download(tmp_path: Path) -> None:
    """Full live HTTP loop: POST video-produce -> GET /products -> Range preview -> MP4 & ZIP download."""
    ws = tmp_path / "ws"
    (ws / "data" / "products").mkdir(parents=True)
    token = "test-studio-one-click-e2e-token-12345678"

    sig = inspect.signature(create_status_server)
    cand = {
        "task_db": ws / "data" / "tasks" / "muse.sqlite3",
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
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"

    try:
        # Patch only TTS synthesizer to deterministic WAV so this test is fast and hermetic,
        # while running real FFmpeg, real Commander DAG, real QA, real VideoProductBuilder, and real HTTP streaming.
        with unittest.mock.patch(
            "muse.one_click_video.synthesize_cantonese_segment_payload_with_runtime",
            side_effect=_synth_wav,
        ), unittest.mock.patch(
            "muse.one_click_video.preflight_cantonese_tts_runtime",
            return_value={"status": "ready", "model_loaded": True},
        ):
            status, _hdrs, raw = _http_req(
                f"{base_url}/api/v1/commander/video-produce",
                method="POST",
                token=token,
                body={
                    "topic": "StudioView 全链路一键出片实测",
                    "platform": "douyin",
                    "language": "zh-HK",
                    "shot_source": "auto",
                    "color_grade": "cinema_teal_orange",
                    "camera_easing": "ease_in_out_cubic",
                    "burn_ass_subtitles": False,
                    "approved_by": "user:studio-operator",
                    "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
                },
            )
        assert status == 201, f"HTTP {status}: {raw.decode('utf-8', 'replace')}"
        payload = json.loads(raw.decode("utf-8"))
        prod = payload["production"]
        assert prod["ok"] is True
        assert prod["qa_passed"] is True
        assert prod["initiative_id"] and prod["version_id"]
        assert prod["width"] == 1080 and prod["height"] == 1920 and prod["fps"] == 24
        assert prod["duration_seconds"] is not None and prod["duration_seconds"] > 1.0
        assert isinstance(prod["audio_lufs"], (int, float))
        assert len(prod["video_sha256"]) == 64 and len(prod["zip_sha256"]) == 64

        init_id = prod["initiative_id"]
        ver_id = prod["version_id"]

        # 1. Verify /api/v1/products surfaces real video_metrics (no ?x? gap)
        st_list, _, raw_list = _http_req(f"{base_url}/api/v1/products?limit=20", token=token)
        assert st_list == 200
        products_list = json.loads(raw_list.decode("utf-8"))["products"]
        matched = [p for p in products_list if p["initiative_id"] == init_id and p["version_id"] == ver_id]
        assert len(matched) == 1
        row = matched[0]
        assert row["video_metrics"]["width"] == 1080
        assert row["video_metrics"]["height"] == 1920
        assert row["video_metrics"]["fps"] == 24
        assert row["video_metrics"]["duration_seconds"] > 1.0

        # 2. Verify Range 206 streaming for <video> preview
        st_rng, hdr_rng, chunk = _http_req(
            f"{base_url}/api/v1/products/{init_id}/{ver_id}/preview",
            token=token,
            extra_headers={"Range": "bytes=0-1023"},
        )
        assert st_rng == 206
        assert len(chunk) == 1024
        assert hdr_rng.get("Accept-Ranges") == "bytes"

        # 3. Verify full MP4 download matches video_sha256
        st_mp4, _, mp4_bytes = _http_req(f"{base_url}/api/v1/products/{init_id}/{ver_id}/video", token=token)
        assert st_mp4 == 200
        assert hashlib.sha256(mp4_bytes).hexdigest() == prod["video_sha256"]

        # 4. Verify ZIP download is a valid archive matching zip_sha256
        st_zip, _, zip_bytes = _http_req(f"{base_url}/api/v1/products/{init_id}/{ver_id}/download", token=token)
        assert st_zip == 200
        assert hashlib.sha256(zip_bytes).hexdigest() == prod["zip_sha256"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            assert zf.testzip() is None
            assert {"video.mp4", "subtitles.srt", "qa-report.json", "storyboard.json", "README.md"}.issubset(
                set(zf.namelist())
            )

        # 5. Verify Commander video-media playback endpoint also serves the MP4
        st_cm, hdr_cm, cm_bytes = _http_req(f"{base_url}{prod['preview_url']}", token=token)
        assert st_cm == 200
        assert hdr_cm.get("Content-Type") == "video/mp4"
        assert hashlib.sha256(cm_bytes).hexdigest() == prod["video_sha256"]
    finally:
        server.shutdown()
        server.server_close()
