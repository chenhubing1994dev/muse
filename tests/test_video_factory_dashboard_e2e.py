"""Live HTTP + Dashboard Video Factory 19-scenario end-to-end verification."""
from __future__ import annotations

import hashlib
import http.server
import inspect
import json
import math
import struct
import threading
import unittest.mock
import urllib.error
import urllib.request
import wave
from pathlib import Path

from muse.muse_commander import MuseCommander
from muse.one_click_video import read_video_generation_telemetry, run_one_click_video_via_commander
from muse.status_api import create_status_server


def _synth_wav(_text: str, out_wav: Path, **_kwargs) -> dict:
    sr = 24000
    dur = 2.5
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
        with opener.open(req, timeout=90) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), err.read()


def _start_mock_comfyui() -> tuple[http.server.ThreadingHTTPServer, threading.Thread, str]:
    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            return

        def do_GET(self):
            if self.path == "/system_stats":
                payload = {
                    "system": {"comfyui_version": "0.23.0"},
                    "devices": [{
                        "name": "AMD Radeon RX 6750 GRE 12GB",
                        "vram_total": 12 * 1024**3,
                        "vram_free": int(11.2 * 1024**3),
                    }],
                }
            elif self.path == "/queue":
                payload = {"queue_running": [], "queue_pending": []}
            elif self.path == "/object_info/CheckpointLoaderSimple":
                payload = {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[]]}}}}
            elif self.path == "/object_info/UNETLoader":
                payload = {"UNETLoader": {"input": {"required": {"unet_name": [["wan2.1_t2v_1.3B_fp16.safetensors"]]}}}}
            elif self.path == "/object_info/CLIPLoader":
                payload = {"CLIPLoader": {"input": {"required": {"clip_name": [["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]]}}}}
            elif self.path == "/object_info/VAELoader":
                payload = {"VAELoader": {"input": {"required": {"vae_name": [["wan_2.1_vae.safetensors"]]}}}}
            else:
                self.send_response(404)
                self.end_headers()
                return
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, th, f"http://127.0.0.1:{srv.server_address[1]}"


def test_dashboard_video_factory_full_19_scenario_e2e(tmp_path: Path) -> None:
    ws = tmp_path / "vf-e2e-ws"
    ws.mkdir(parents=True, exist_ok=True)
    token = "vf-e2e-dashboard-token-1234567890abcdef"

    # Baseline real 3-shot video via MuseCommander
    base = run_one_click_video_via_commander(
        ws,
        topic="Dashboard E2E 香港霓虹夜景",
        platform="bilibili",
        shot_source="pil",
        narration_synthesizer=_synth_wav,
        approved_by="user:e2e-owner",
    )
    assert base["ok"] is True
    plan_id = base["plan_id"]

    # Scenario 4 & 5 & 6: ComfyUI online state & GPU/tier update via loopback probe
    mock_srv, mock_th, mock_endpoint = _start_mock_comfyui()
    try:
        online_tel = read_video_generation_telemetry(ws, comfyui_endpoint=mock_endpoint)
        assert online_tel["comfyui"]["online"] is True
        assert online_tel["comfyui"]["api_health"] == "healthy"
        assert online_tel["comfyui"]["model_status"] == "wan21_split_ready"
        assert online_tel["gpu"]["vram_total_gib"] == 12.0
        assert online_tel["gpu"]["vram_free_gib"] == 11.2
        assert online_tel["gpu"]["recommended_tier"] == "S2"
        assert online_tel["gpu"]["recommended_tier_hardware_verified"] is False
        assert set(online_tel["wan21_tiers"].keys()) == {"S0", "S1", "S2", "S3", "S4"}
        assert online_tel["wan21_tiers"]["S0"]["verification_status"] == "HARDWARE_VERIFIED"
        assert online_tel["wan21_tiers"]["S2"]["verification_status"] == "RECOMMENDED_RUNNABLE"
        assert online_tel["wan21_tiers"]["S2"]["hardware_verified_on_host"] is False
    finally:
        mock_srv.shutdown()
        mock_srv.server_close()
        mock_th.join(timeout=5)

    # Start real Sidecar HTTP server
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
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        base_url = f"http://127.0.0.1:{port}"

        # Scenario 11: Unauthorized request rejected (401)
        code, _, _ = _http_req(f"{base_url}/api/v1/commander/video-telemetry")
        assert code == 401
        code, _, _ = _http_req(f"{base_url}/api/v1/commander/video-media?plan_id={plan_id}&version=0")
        assert code == 401

        # Scenarios 2, 3, 7, 8: Fetch real telemetry, verify video & shot list
        code, _, raw = _http_req(f"{base_url}/api/v1/commander/video-telemetry", token=token)
        assert code == 200
        tel = json.loads(raw.decode("utf-8"))["telemetry"]
        assert "gpu" in tel and "wan21_tiers" in tel and "S4" in tel["wan21_tiers"]
        run = next(r for r in tel["video_runs"] if r["plan_id"] == plan_id)
        assert run["video_id"] == plan_id
        assert run["version_count"] == 1
        assert len(run["shots"]) >= 3
        target_shot = next(s for s in run["shots"] if s["scene_id"] == "scene_core")
        assert target_shot["clip_sha256"] and target_shot["preview_url"]

        # Scenario 12: Invalid confirmation token rejected (400)
        code, _, _ = _http_req(
            f"{base_url}/api/v1/commander/video-rework",
            method="POST",
            token=token,
            body={
                "plan_id": plan_id,
                "scene_id": "scene_core",
                "revision_reason": "Bad token test",
                "approved_by": "user:e2e-owner",
                "confirmation": "INVALID-TOKEN",
            },
        )
        assert code == 400

        # Scenario 13: Non-human operator rejected (403)
        code, _, _ = _http_req(
            f"{base_url}/api/v1/commander/video-rework",
            method="POST",
            token=token,
            body={
                "plan_id": plan_id,
                "scene_id": "scene_core",
                "revision_reason": "Non-human test",
                "approved_by": "agent:rogue",
                "confirmation": "REWORK-VIDEO-SHOT",
            },
        )
        assert code == 403

        # Scenarios 9, 10, 14: Legal single-shot rework via MuseCommander
        code, _, raw = _http_req(
            f"{base_url}/api/v1/commander/video-rework",
            method="POST",
            token=token,
            body={
                "plan_id": plan_id,
                "scene_id": "scene_core",
                "revision_reason": "增强核心镜头对比度与电影感",
                "revision_prompt": "high contrast neon rain alley",
                "shot_source": "pil",
                "wan21_num_frames": 1,
                "approved_by": "user:e2e-owner",
                "confirmation": "REWORK-VIDEO-SHOT",
            },
        )
        assert code == 200
        rw = json.loads(raw.decode("utf-8"))["rework"]
        assert rw["ok"] is True
        task_id = rw["commander_task_id"]
        assert task_id and rw["approval_status"] == "approved" and rw["execution_status"] == "succeeded"
        rec = rw["record"]
        assert rec["version"] == 1
        assert rec["original_scene_sha256"] != rec["new_scene_sha256"]
        assert rec["untouched_scenes_preserved"] is True
        assert rec["full_decode_rc"] == 0

        # Scenario 15: TaskQueue holds the real Commander task
        with MuseCommander(ws / "data" / "commander") as cmd:
            queued = cmd.queue.get(task_id)
            assert queued is not None and queued["status"] == "succeeded"

        # Scenarios 16 & 17: Reload recovery — fresh GET recovers persisted version & task_id
        code, _, raw = _http_req(f"{base_url}/api/v1/commander/video-telemetry", token=token)
        assert code == 200
        tel2 = json.loads(raw.decode("utf-8"))["telemetry"]
        run2 = next(r for r in tel2["video_runs"] if r["plan_id"] == plan_id)
        assert run2["version_count"] == 2
        assert len(run2["rework_versions"]) == 1
        v1 = run2["rework_versions"][0]
        assert v1["commander_task_id"] == task_id
        assert v1["untouched_scenes_preserved"] is True

        # Scenario 18: Original v0 & new v1 preview (200 + 206 Range)
        code, hdrs, orig_bytes = _http_req(f"{base_url}{run2['preview_url']}", token=token)
        assert code == 200
        assert hdrs.get("Content-Type") == "video/mp4"
        assert "inline" in hdrs.get("Content-Disposition", "")
        assert hashlib.sha256(orig_bytes).hexdigest() == v1["original_final_sha256"]

        code, hdrs, partial = _http_req(
            f"{base_url}{v1['preview_url']}",
            token=token,
            extra_headers={"Range": "bytes=0-1023"},
        )
        assert code == 206
        assert len(partial) == 1024
        assert "bytes 0-1023/" in hdrs.get("Content-Range", "")

        # Scenario 19: New version download (attachment + SHA-256 integrity)
        code, hdrs, dl_bytes = _http_req(f"{base_url}{v1['download_url']}", token=token)
        assert code == 200
        assert "attachment" in hdrs.get("Content-Disposition", "")
        assert hashlib.sha256(dl_bytes).hexdigest() == v1["new_final_sha256"]
        assert v1["new_final_sha256"] != v1["original_final_sha256"]

        # Scenario 20: POST /api/v1/commander/comfyui-start enforces human identity & returns safe payload
        code, _, _ = _http_req(
            f"{base_url}/api/v1/commander/comfyui-start",
            method="POST",
            token=token,
            body={"approved_by": "agent:bot", "confirmation": "START-LOCAL-COMFYUI"},
        )
        assert code == 403
        with unittest.mock.patch(
            "muse.one_click_video.start_local_comfyui",
            return_value={
                "ok": True,
                "already_running": True,
                "endpoint": "http://127.0.0.1:8188",
                "stdout_log": "C:\\secret\\host\\path.log",
                "probe": {"online": True, "api_health": "healthy"},
            },
        ):
            code, _, raw = _http_req(
                f"{base_url}/api/v1/commander/comfyui-start",
                method="POST",
                token=token,
                body={"approved_by": "user:owner", "confirmation": "START-LOCAL-COMFYUI", "cpu_vae": False},
            )
            assert code == 200
            start_body = json.loads(raw.decode("utf-8"))["comfyui_start"]
            assert start_body["ok"] is True
            assert "stdout_log" not in start_body

        # Scenario 21: POST /api/v1/commander/video-produce validates language/shot_source/template & runs via Commander
        code, _, _ = _http_req(
            f"{base_url}/api/v1/commander/video-produce",
            method="POST",
            token=token,
            body={
                "topic": "测试",
                "language": "fr-FR",
                "shot_source": "wan21",
                "approved_by": "user:owner",
                "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
            },
        )
        assert code == 400
        with unittest.mock.patch(
            "muse.one_click_video.run_one_click_video_via_commander",
            return_value={
                "ok": True,
                "plan_id": "vid-ui-demo0001",
                "statuses": {"plan_script": "succeeded"},
                "qa": {"passed": True, "duration_seconds": 12.5},
                "product": {"video_bytes": 123456, "zip_bytes": 234567, "scene_sources": []},
            },
        ) as mock_prod:
            code, _, raw = _http_req(
                f"{base_url}/api/v1/commander/video-produce",
                method="POST",
                token=token,
                body={
                    "topic": "仪表盘一键出片测试",
                    "platform": "bilibili",
                    "template_id": "knowledge_explainer",
                    "language": "zh-CN",
                    "shot_source": "wan21",
                    "approved_by": "user:owner",
                    "confirmation": "PRODUCE-ONE-CLICK-VIDEO",
                },
            )
            assert code == 201
            prod_body = json.loads(raw.decode("utf-8"))["production"]
            assert prod_body["ok"] is True
            assert prod_body["language"] == "zh-CN"
            assert prod_body["shot_source"] == "wan21"
            assert prod_body["template_id"] == "knowledge_explainer"
            assert mock_prod.call_args.kwargs["language"] == "zh-CN"
            assert mock_prod.call_args.kwargs["shot_source"] == "wan21"
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=5)
