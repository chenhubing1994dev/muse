"""Tests for LM Studio + ComfyUI shared 12GB VRAM coordination & Dashboard API."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from muse.commander_api import handle_commander
from muse.gpu_resources import (
    GpuResourceCoordinator,
    coordinate_shared_vram,
    inspect_shared_vram_state,
)
from muse.model_service import probe_lmstudio_runtime, unload_lmstudio_models
from muse.wan_video import WanVideoError, generate_wan21_t2v


class SharedVramCoordinationTests(unittest.TestCase):
    def test_probe_lmstudio_runtime_distinguishes_offline_idle_and_loaded(self) -> None:
        rej = probe_lmstudio_runtime("https://example.com/v1")
        self.assertEqual(rej["status"], "endpoint_rejected")

        with patch("muse.model_service.LMStudioClient.list_models", return_value=[]):
            idle = probe_lmstudio_runtime("http://127.0.0.1:1234/v1")
        self.assertTrue(idle["online"])
        self.assertEqual(idle["status"], "idle_no_models")
        self.assertEqual(idle["loaded_model_count"], 0)

        with patch("muse.model_service.LMStudioClient.list_models", return_value=[{"id": "qwen2.5-7b-instruct"}]):
            loaded = probe_lmstudio_runtime("http://127.0.0.1:1234/v1")
        self.assertTrue(loaded["online"])
        self.assertEqual(loaded["status"], "models_loaded")
        self.assertEqual(loaded["loaded_model_count"], 1)
        self.assertEqual(loaded["loaded_models"], ["qwen2.5-7b-instruct"])

        # LM Studio v0.3+ /v1/models lists downloaded models; /api/v0/models reports state="not-loaded"
        with (
            patch("muse.model_service.LMStudioClient.list_models", return_value=[{"id": "deep"}, {"id": "voxcpm2"}]),
            patch("muse.model_service._fetch_lmstudio_v0_model_states", return_value={"deep": "not-loaded", "voxcpm2": "not-loaded"}),
        ):
            v0_idle = probe_lmstudio_runtime("http://127.0.0.1:1234/v1")
        self.assertTrue(v0_idle["online"])
        self.assertEqual(v0_idle["status"], "idle_no_models")
        self.assertEqual(v0_idle["loaded_model_count"], 0)
        self.assertEqual(v0_idle["installed_model_count"], 2)

    def test_unload_lmstudio_models_runs_lms_unload_all_and_verifies_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_cli = Path(tmp) / "lms.exe"
            fake_cli.write_bytes(b"")
            states = [
                {"online": True, "status": "models_loaded", "loaded_model_count": 1, "loaded_models": ["m1"], "lms_cli_available": True, "latency_ms": 2.0},
                {"online": True, "status": "idle_no_models", "loaded_model_count": 0, "loaded_models": [], "lms_cli_available": True, "latency_ms": 2.0},
            ]
            seen_argv: list[list[str]] = []

            def fake_runner(argv, **_kw):
                seen_argv.append(list(argv))
                return subprocess.CompletedProcess(argv, 0, "Unloaded all models", "")

            with patch("muse.model_service.probe_lmstudio_runtime", side_effect=states):
                res = unload_lmstudio_models("http://127.0.0.1:1234/v1", runner=fake_runner, cli_path=fake_cli)
            self.assertEqual(res["status"], "unloaded")
            self.assertTrue(res["unloaded"])
            self.assertEqual(seen_argv[0][1:], ["unload", "--all"])

    def test_wait_for_video_access_allows_idle_lmstudio_with_zero_models(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            coord = GpuResourceCoordinator(Path(tmp) / "gpu.sqlite3")
            lease_id = coord.acquire("video_generation", "wan-job")
            try:
                res = coord.wait_for_video_access(
                    lease_id,
                    lambda: {"status": "no_models", "provider": "lmstudio", "model_count": 0},
                    timeout_seconds=0,
                )
                self.assertEqual(res["mode"], "lmstudio_idle_no_models")
            finally:
                coord.release(lease_id)

    def test_inspect_and_coordinate_shared_vram_both_directions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            db = ws / "data" / "gpu-resources.sqlite3"
            comfy_online = {
                "online": True,
                "active_queue_running": 0,
                "active_queue_pending": 0,
                "vram_total_bytes": 12 * 1024**3,
                "vram_free_bytes": int(10.5 * 1024**3),
            }
            lms_loaded = {
                "online": True,
                "status": "models_loaded",
                "loaded_model_count": 1,
                "loaded_models": ["qwen-7b"],
                "lms_cli_available": True,
                "latency_ms": 1.2,
            }
            with patch("muse.model_service.probe_lmstudio_runtime", return_value=lms_loaded):
                snap = inspect_shared_vram_state(ws, resource_db=db, comfyui_probe=comfy_online)
            self.assertEqual(snap["coordination_state"], "contention_lmstudio_loaded")
            self.assertTrue(snap["can_yield_to_comfyui"])
            self.assertTrue(snap["can_yield_to_lmstudio"])

            lms_idle = {**lms_loaded, "status": "idle_no_models", "loaded_model_count": 0, "loaded_models": []}
            with (
                patch(
                    "muse.model_service.unload_lmstudio_models",
                    return_value={"status": "unloaded", "unloaded": True, "before": lms_loaded, "after": lms_idle},
                ),
                patch("muse.model_service.probe_lmstudio_runtime", return_value=lms_idle),
                patch("muse.one_click_video.probe_comfyui_shot_source", return_value=comfy_online),
            ):
                out = coordinate_shared_vram(ws, action="yield_to_comfyui", resource_db=db)
            self.assertTrue(out["ok"])
            self.assertEqual(out["vram_coordination"]["coordination_state"], "ready_for_video")
            self.assertEqual(out["vram_coordination"]["lmstudio_memory_release"]["status"], "unloaded")

            with (
                patch(
                    "muse.wan_video._request_comfyui_model_release",
                    return_value={"status": "released", "vram_total_bytes": 12 * 1024**3, "vram_free_bytes": 11 * 1024**3, "vram_free_ratio": 0.91},
                ),
                patch("muse.model_service.probe_lmstudio_runtime", return_value=lms_idle),
                patch("muse.one_click_video.probe_comfyui_shot_source", return_value=comfy_online),
            ):
                out2 = coordinate_shared_vram(ws, action="yield_to_lmstudio", resource_db=db)
            self.assertTrue(out2["ok"])
            self.assertEqual(out2["vram_coordination"]["comfyui_memory_release"]["status"], "released")

    def test_generate_wan21_t2v_auto_unload_fails_closed_if_unload_unconfirmed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_mp4 = Path(tmp) / "clip.mp4"
            loaded = {"online": True, "status": "models_loaded", "loaded_model_count": 1, "loaded_models": ["m"], "lms_cli_available": False}
            with (
                patch("muse.model_service.probe_lmstudio_runtime", return_value=loaded),
                patch("muse.model_service.unload_lmstudio_models", return_value={"status": "cli_missing", "unloaded": False}),
            ):
                with self.assertRaisesRegex(WanVideoError, "LM Studio has loaded models"):
                    generate_wan21_t2v("sunrise", out_mp4, auto_unload_lmstudio=True)

    def test_commander_api_vram_coordinate_enforces_human_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            code_403, _ = handle_commander(
                "POST",
                "/api/v1/commander/vram-coordinate",
                json.dumps({"action": "yield_to_comfyui", "approved_by": "agent:bot", "confirmation": "COORDINATE-SHARED-VRAM"}).encode("utf-8"),
                ws,
            )
            self.assertEqual(code_403, 403)
            code_400, _ = handle_commander(
                "POST",
                "/api/v1/commander/vram-coordinate",
                json.dumps({"action": "bad_action", "approved_by": "user:owner", "confirmation": "COORDINATE-SHARED-VRAM"}).encode("utf-8"),
                ws,
            )
            self.assertEqual(code_400, 400)
            with patch(
                "muse.gpu_resources.coordinate_shared_vram",
                return_value={"ok": True, "action": "yield_to_comfyui", "operation": {"status": "already_idle"}, "vram_coordination": {"coordination_state": "ready_for_video"}},
            ):
                code_200, payload = handle_commander(
                    "POST",
                    "/api/v1/commander/vram-coordinate",
                    json.dumps({"action": "yield_to_comfyui", "approved_by": "user:owner", "confirmation": "COORDINATE-SHARED-VRAM"}).encode("utf-8"),
                    ws,
                )
            self.assertEqual(code_200, 200)
            self.assertTrue(payload["coordination"]["ok"])


if __name__ == "__main__":
    unittest.main()
