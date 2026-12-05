from __future__ import annotations

import tempfile
import unittest
import inspect
from pathlib import Path

from muse.video_product_builder import VideoProductBuilder, VideoProductError


class VideoTtsAdapterRoutingTests(unittest.TestCase):
    def test_build_from_prompt_exposes_explicit_tts_engine_configuration(self):
        self.assertIn("narration_engine_config", inspect.signature(VideoProductBuilder.build_from_prompt).parameters)

    def test_build_from_prompt_rejects_index_mlx_on_windows_before_any_render(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = VideoProductBuilder(Path(temp))
            with self.assertRaisesRegex(VideoProductError, "unsupported: IndexTTS MLX requires macOS on Apple Silicon"):
                builder.build_from_prompt(
                    "single shot", "a calm cinematic scene",
                    narration_script="这是一句粤语旁白。",
                    narration_engine_config={
                        "engine": "index_mlx", "runtime": {}, "reference_audio": {},
                    },
                )

    def test_build_from_prompt_rejects_unknown_engine_without_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = VideoProductBuilder(Path(temp))
            with self.assertRaisesRegex(VideoProductError, "unknown narration engine"):
                builder.build_from_prompt(
                    "single shot", "a calm cinematic scene",
                    narration_script="旁白不应回退到别的引擎。",
                    narration_engine_config={"engine": "unknown_engine"},
                )

    def test_index_mlx_refuses_windows_before_any_wan_job_is_started(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = VideoProductBuilder(Path(temp))
            with self.assertRaisesRegex((RuntimeError, VideoProductError), "unsupported"):
                builder.build_from_scenes(
                    "IndexTTS platform test",
                    [{"prompt": "shot 1", "duration_seconds": 2},
                     {"prompt": "shot 2", "duration_seconds": 2}],
                    narration_engine_config={
                        "engine": "index_mlx",
                        "runtime": {},
                        "reference_audio": {},
                    },
                    narration_script="这段旁白不应在 Windows 上合成。",
                )

    def test_unknown_engine_fails_closed_without_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            builder = VideoProductBuilder(Path(temp))
            with self.assertRaisesRegex((RuntimeError, VideoProductError), "unknown narration engine"):
                builder.build_from_scenes(
                    "Unknown TTS test",
                    [{"prompt": "shot 1", "duration_seconds": 2},
                     {"prompt": "shot 2", "duration_seconds": 2}],
                    narration_engine_config={"engine": "silent_fallback"},
                    narration_script="未知引擎不可回退。",
                )


if __name__ == "__main__":
    unittest.main()
