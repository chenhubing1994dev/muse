"""Unit tests for Muse out-of-the-box video CLI, TTS path resolution, and Wan 2.1 ROCm safety."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from muse.cli import SUBCOMMANDS
from muse.one_click_video import (
    _resolve_cantonese_tts_paths,
    build_wan21_workflow,
    diagnose_video_environment,
    resolve_comfyui_portable_launch_spec,
)
from muse.wan_video import build_wan21_t2v_workflow


class VideoOutOfBoxCliTests(unittest.TestCase):
    def test_cli_registers_one_click_video_subcommand(self) -> None:
        self.assertIn("one-click-video", SUBCOMMANDS)
        self.assertEqual(SUBCOMMANDS["one-click-video"][0], "muse.one_click_video")

    def test_cantonese_tts_paths_fall_back_to_repo_root_and_respect_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "isolated_ws"
            ws.mkdir()
            env_pkg = Path(tmp) / "env_pkg"
            env_mdl = Path(tmp) / "env_mdl"
            env_pkg.mkdir()
            env_mdl.mkdir()

            with patch.dict(
                os.environ,
                {
                    "MUSE_CANTO_TTS_PACKAGES_DIR": str(env_pkg),
                    "MUSE_CANTO_TTS_MODEL_DIR": str(env_mdl),
                },
                clear=False,
            ):
                pkg, mdl = _resolve_cantonese_tts_paths(ws)
                self.assertEqual(pkg, env_pkg.resolve())
                self.assertEqual(mdl, env_mdl.resolve())

            explicit_pkg = Path(tmp) / "explicit_pkg"
            explicit_mdl = Path(tmp) / "explicit_mdl"
            pkg2, mdl2 = _resolve_cantonese_tts_paths(ws, explicit_pkg, explicit_mdl)
            self.assertEqual(pkg2, explicit_pkg.resolve())
            self.assertEqual(mdl2, explicit_mdl.resolve())

    def test_wan21_workflows_default_clip_loader_to_default_and_allow_cpu(self) -> None:
        graph = build_wan21_t2v_workflow(
            "Sunrise over mountains",
            aspect_ratio="16:9",
            duration_seconds=1.1,
            steps=10,
            filename_prefix="muse_wan21_0123456789abcdef",
        )
        self.assertEqual(graph["3"]["class_type"], "CLIPLoader")
        self.assertEqual(graph["3"]["inputs"]["device"], "default")

        graph_cpu = build_wan21_t2v_workflow(
            "Sunrise over mountains",
            aspect_ratio="16:9",
            duration_seconds=1.1,
            steps=10,
            filename_prefix="muse_wan21_0123456789abcdef",
            clip_device="cpu",
        )
        self.assertEqual(graph_cpu["3"]["inputs"]["device"], "cpu")

        with self.assertRaises(ValueError):
            build_wan21_t2v_workflow(
                "Sunrise over mountains",
                filename_prefix="muse_wan21_0123456789abcdef",
                clip_device="cuda",
            )

        wf, _ = build_wan21_workflow(
            prompt="Sunrise over mountains",
            negative_prompt="blurry",
            width=832,
            height=480,
            num_frames=17,
            diffusion_model="wan2.1_t2v_1.3B_fp16.safetensors",
            text_encoder="umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            vae="wan_2.1_vae.safetensors",
        )
        self.assertEqual(wf["3"]["inputs"]["device"], "default")
        self.assertEqual(wf["9"]["class_type"], "VAEDecodeTiled")

    def test_resolve_comfyui_portable_launch_spec_includes_rocm_safe_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ComfyUI_windows_portable"
            (root / "python_embeded").mkdir(parents=True)
            (root / "ComfyUI").mkdir(parents=True)
            (root / "python_embeded" / "python.exe").write_bytes(b"")
            (root / "ComfyUI" / "main.py").write_text("# stub\n", encoding="utf-8")

            spec = resolve_comfyui_portable_launch_spec(root, port=8199)
            self.assertTrue(spec["found"])
            self.assertEqual(spec["endpoint"], "http://127.0.0.1:8199")
            cmd = spec["command"]
            self.assertIn("--disable-async-offload", cmd)
            self.assertIn("--disable-pinned-memory", cmd)
            self.assertNotIn("--cpu-vae", cmd)
            self.assertIn("8199", cmd)

            spec_cpu_vae = resolve_comfyui_portable_launch_spec(root, port=8199, cpu_vae=True)
            self.assertIn("--cpu-vae", spec_cpu_vae["command"])

    def test_diagnose_video_environment_reports_structured_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_inv = type(
                "FakeInv",
                (),
                {
                    "tools": (
                        type("T", (), {"tool_id": "ffmpeg", "executable": "ffmpeg.exe"})(),
                        type("T", (), {"tool_id": "ffprobe", "executable": "ffprobe.exe"})(),
                    ),
                    "ffmpeg_version": "8.1.1",
                    "hardware_encoders": ("h264_amf",),
                },
            )()
            with (
                patch("muse.one_click_video.discover_media_tools", return_value=fake_inv),
                patch("muse.one_click_video.preflight_cantonese_tts_runtime", return_value={"status": "ready"}),
                patch(
                    "muse.one_click_video.probe_comfyui_shot_source",
                    return_value={"online": False, "ready_for_diffusion": False, "api_health": "offline"},
                ),
            ):
                report = diagnose_video_environment(tmp)
                self.assertTrue(report["core_ready"])
                self.assertFalse(report["ai_video_ready"])
                self.assertEqual(report["ffmpeg"]["version"], "8.1.1")
                self.assertTrue(report["cantonese_tts"]["ready"])


if __name__ == "__main__":
    unittest.main()
