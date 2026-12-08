"""Unit tests for Muse out-of-the-box video CLI, TTS path resolution, and Wan 2.1 ROCm safety."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from muse.cli import SUBCOMMANDS
from muse.one_click_video import (
    SHOT_SOURCES,
    _resolve_cantonese_tts_paths,
    _resolve_mandarin_piper_paths,
    build_wan21_workflow,
    diagnose_video_environment,
    resolve_comfyui_portable_launch_spec,
    run_one_click_video_via_commander,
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

    def test_one_click_video_supports_mixed_wan21_dynamic_mp4_and_pil_shots(self) -> None:
        import math
        import shutil
        import struct
        import subprocess
        import wave
        from muse.media import discover_media_tools

        self.assertIn("wan21", SHOT_SOURCES)
        inv = discover_media_tools()
        tools = {t.tool_id: t for t in inv.tools}
        if "ffmpeg" not in tools or "ffprobe" not in tools:
            self.skipTest("ffmpeg/ffprobe unavailable")
        ffmpeg_exe = tools["ffmpeg"].executable

        with tempfile.TemporaryDirectory(prefix="muse_wan21_mix_") as tmp:
            root = Path(tmp)
            sample_clip = root / "sample_wan21.mp4"
            subprocess.run(
                [
                    ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=480x320:rate=16:duration=1.2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(sample_clip),
                ],
                check=True, capture_output=True, text=True, encoding="utf-8", errors="replace",
            )

            def fake_tts(segments, out_wav, **_kw):
                sr = 24000
                dur_each = 1.5
                frames = bytearray()
                timed = []
                cursor = 0.0
                for idx, seg in enumerate(segments):
                    n = int(sr * dur_each)
                    freq = 330.0 + idx * 40.0
                    for i in range(n):
                        val = int(9000 * math.sin(2 * math.pi * freq * i / sr))
                        frames.extend(struct.pack("<h", val))
                    timed.append({
                        "start_seconds": cursor,
                        "end_seconds": cursor + dur_each,
                        "duration_seconds": dur_each,
                    })
                    cursor += dur_each
                with wave.open(str(out_wav), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(bytes(frames))
                return {"segments": timed}

            calls: list[str] = []

            def fake_wan21(*, output_mp4, prompt, **_kw):
                calls.append(prompt)
                shutil.copy2(sample_clip, output_mp4)
                return {"output_path": str(output_mp4), "frames": 17, "prompt_id": "test-wan21-prompt-1"}

            scenes = [
                {"id": "s1", "title": "动态开场", "narration": "第一段动态镜头。", "visual_prompt": "sunrise mountain", "shot_source": "wan21"},
                {"id": "s2", "title": "静态图表", "narration": "第二段静态板式。", "visual_prompt": "clean chart", "shot_source": "pil"},
            ]
            res = run_one_click_video_via_commander(
                root,
                topic="混剪动态视频测试",
                platform="bilibili",
                scenes=scenes,
                narration_synthesizer=fake_tts,
                shot_source="pil",
                wan21_video_renderer=fake_wan21,
            )
            self.assertTrue(res["ok"], f"pipeline failed: {res}")
            self.assertEqual(len(calls), 1)
            sources = res["product"]["scene_sources"]
            self.assertEqual(sources[0]["actual_source"], "wan21")
            self.assertEqual(sources[0]["provenance_category"], "AI_GENERATED")
            self.assertEqual(sources[1]["actual_source"], "pil")
            self.assertEqual(sources[1]["provenance_category"], "DETERMINISTIC_RENDER")

    def test_mandarin_piper_paths_respect_env_and_require_json_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "piper.exe"
            exe.write_bytes(b"")
            mdl = root / "zh_CN-huayan-medium.onnx"
            mdl.write_bytes(b"onnx")
            Path(f"{mdl}.json").write_text("{}", encoding="utf-8")

            with patch.dict(
                os.environ,
                {"MUSE_PIPER_EXECUTABLE": str(exe), "MUSE_PIPER_MODEL": str(mdl)},
                clear=False,
            ):
                got_exe, got_mdl = _resolve_mandarin_piper_paths(root)
                self.assertEqual(got_exe, exe.resolve())
                self.assertEqual(got_mdl, mdl.resolve())


if __name__ == "__main__":
    unittest.main()
