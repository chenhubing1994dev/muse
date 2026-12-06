"""Weight-free ComfyUI preflight diagnostics and platform-profile propagation tests."""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from muse.one_click_video import _render_scene_via_comfyui, probe_comfyui_shot_source


class _FakeResp:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self, _n: int = -1) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


class ComfyUIPreflightTests(unittest.TestCase):
    def test_probe_reports_online_but_no_checkpoints_with_gpu_and_hint(self) -> None:
        def fake_open(url: str, timeout: float = 2.0):
            if url.endswith("/system_stats"):
                return _FakeResp({
                    "system": {"comfyui_version": "0.23.0"},
                    "devices": [{"name": "AMD Radeon RX 6750 GRE 12GB", "vram_free": 12000000000}],
                })
            return _FakeResp({
                "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[]]}}}
            })

        opener = mock.Mock()
        opener.open.side_effect = fake_open
        with mock.patch("urllib.request.build_opener", return_value=opener):
            res = probe_comfyui_shot_source("http://127.0.0.1:8188")

        self.assertTrue(res["online"])
        self.assertEqual(res["version"], "0.23.0")
        self.assertEqual(res["gpu_device"], "AMD Radeon RX 6750 GRE 12GB")
        self.assertEqual(res["vram_free_bytes"], 12000000000)
        self.assertFalse(res["ready_for_diffusion"])
        self.assertEqual(res["blocker_code"], "no_checkpoints_installed")
        self.assertIn("checkpoints", res["actionable_hint"])

        with mock.patch("muse.one_click_video.probe_comfyui_shot_source", return_value=res):
            with self.assertRaises(RuntimeError) as ctx:
                _render_scene_via_comfyui(
                    Path("out.png"), prompt="p", negative_prompt="n", width=1024, height=576
                )
            self.assertIn("no checkpoints installed", str(ctx.exception))

    def test_probe_reports_offline_blocker_and_hint(self) -> None:
        opener = mock.Mock()
        opener.open.side_effect = OSError("connection refused")
        with mock.patch("urllib.request.build_opener", return_value=opener):
            res = probe_comfyui_shot_source("http://127.0.0.1:8188")
        self.assertFalse(res["online"])
        self.assertFalse(res["ready_for_diffusion"])
        self.assertEqual(res["blocker_code"], "comfyui_offline")
        self.assertIn("shot_source='pil'", res["actionable_hint"])

    def test_commander_submit_goal_preserves_step_payload_for_bilibili_platform(self) -> None:
        import tempfile
        from muse.muse_commander import MuseCommander

        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            with MuseCommander(ws / "commander") as cmd:
                plan = cmd.submit_goal(
                    "Bilibili 16:9 test",
                    [{
                        "key": "plan_script",
                        "title": "Plan",
                        "role": "researcher",
                        "objective": "plan",
                        "handler": "video_p0.plan_script",
                        "payload": {"topic": "T", "platform": "bilibili", "language": "zh-HK"},
                    }],
                    plan_id="bili-prop-1",
                )
                tid = plan["tickets"][0]["task_id"]
                ticket = cmd.queue.get(tid)
                self.assertEqual(ticket["payload"]["step_payload"]["platform"], "bilibili")

    def test_probe_detects_wan21_split_weight_pipeline_as_ready(self) -> None:
        def fake_open(url: str, timeout: float = 2.0):
            if url.endswith("/system_stats"):
                return _FakeResp({
                    "system": {"comfyui_version": "0.23.0"},
                    "devices": [{"name": "AMD Radeon RX 6750 GRE 12GB", "vram_free": 12000000000}],
                })
            if url.endswith("/object_info/CheckpointLoaderSimple"):
                return _FakeResp({"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [[]]}}}})
            if url.endswith("/object_info/UNETLoader"):
                return _FakeResp({"UNETLoader": {"input": {"required": {"unet_name": [["wan2.1_t2v_1.3B_fp16.safetensors"]]}}}})
            if url.endswith("/object_info/CLIPLoader"):
                return _FakeResp({"CLIPLoader": {"input": {"required": {"clip_name": [["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]]}}}})
            if url.endswith("/object_info/VAELoader"):
                return _FakeResp({"VAELoader": {"input": {"required": {"vae_name": [["wan_2.1_vae.safetensors", "taesd"]]}}}})
            return _FakeResp({})

        opener = mock.Mock()
        opener.open.side_effect = fake_open
        with mock.patch("urllib.request.build_opener", return_value=opener):
            res = probe_comfyui_shot_source("http://127.0.0.1:8188")

        self.assertTrue(res["online"])
        self.assertTrue(res["ready_for_diffusion"])
        self.assertEqual(res["pipeline_mode"], "wan21_split")
        self.assertIsNone(res["blocker_code"])
        self.assertEqual(res["diffusion_models"], ["wan2.1_t2v_1.3B_fp16.safetensors"])
        self.assertEqual(res["text_encoders"], ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"])
        self.assertEqual(res["vaes"], ["wan_2.1_vae.safetensors"])


if __name__ == "__main__":
    unittest.main()
