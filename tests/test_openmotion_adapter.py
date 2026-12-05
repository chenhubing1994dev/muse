from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from muse.openmotion_adapter import (
    GSAP_RUNTIME_SHA256,
    OpenMotionExportError,
    export_openmotion_project,
)


class OpenMotionAdapterTests(unittest.TestCase):
    def test_exports_native_hyperframes_timeline_with_separate_tracks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first.mp4", root / "second.mp4"
            voice, music = root / "voice.wav", root / "music.wav"
            first.write_bytes(b"first-video")
            second.write_bytes(b"second-video")
            voice.write_bytes(b"voice-audio")
            music.write_bytes(b"music-audio")
            output = root / "openmotion-project"

            result = export_openmotion_project(
                output,
                title="Muse 超融合样片",
                width=1080,
                height=1920,
                fps=30,
                shots=[
                    {"id": "shot-001", "source": first, "at": 0, "duration": 3, "volume": 0},
                    {"id": "shot-002", "source": second, "at": 2, "duration": 3, "volume": 0},
                ],
                audio_tracks=[
                    {"source": voice, "kind": "narration", "at": 0, "duration": 5, "volume": 1},
                    {"source": music, "kind": "music", "at": 0, "duration": 5, "volume": 0.22},
                ],
                title_cues=[
                    {"start": 0.5, "end": 1.5, "text": "第一句字幕"},
                    {"start": 1.25, "end": 2.25, "text": "重叠字幕"},
                ],
            )

            source = Path(result["index_html"]).read_text(encoding="utf-8")
            manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
            motion = Path(result["motion_md"]).read_text(encoding="utf-8")
            config = json.loads(Path(result["hyperframes_json"]).read_text(encoding="utf-8"))

            self.assertEqual(config["$schema"], "https://hyperframes.heygen.com/schema/hyperframes.json")
            self.assertEqual(config["registry"], "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry")
            self.assertEqual(config["paths"], {"blocks": "compositions", "components": "compositions/components", "assets": "assets"})
            self.assertEqual(config["media"], {"autoProxy": True})
            self.assertIn('data-composition-id="muse-main"', source)
            self.assertIn("data-no-timeline", source)
            self.assertIn('data-duration="5.000"', source)
            self.assertIn('data-track-index="0" muted playsinline', source)
            self.assertIn('data-track-index="1" muted playsinline', source)
            self.assertIn("第一句字幕", source)
            self.assertIn("重叠字幕", source)
            self.assertEqual(source.count("<video "), 2)
            self.assertEqual(source.count("<audio "), 2)
            self.assertEqual(result["track_count"], 6)
            self.assertEqual(manifest["target_hyperframes_version"], "0.9.7")
            self.assertEqual(
                {item["kind"] for item in manifest["tracks"]},
                {"footage", "captions", "narration", "music"},
            )
            self.assertEqual(len(manifest["assets"]), 4)
            self.assertFalse(manifest["transition_visuals_applied"])
            self.assertEqual(manifest["transition_visuals_status"], "none_requested")
            self.assertIn("HyperFrames native HTML composition", motion)
            self.assertIn("| Track |", motion)
            self.assertIn("重叠字幕", motion)
            self.assertEqual(len(result["manifest_sha256"]), 64)

    def test_refuses_to_overwrite_existing_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "shot.mp4"
            source.write_bytes(b"video")
            output = root / "existing"
            output.mkdir()
            (output / "index.html").write_text("human edit", encoding="utf-8")
            with self.assertRaisesRegex(OpenMotionExportError, "new or empty"):
                export_openmotion_project(
                    output, shots=[{"source": source, "at": 0, "duration": 2}],
                )
            self.assertEqual((output / "index.html").read_text(encoding="utf-8"), "human edit")

    def test_rejects_audio_gain_above_hyperframes_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video, audio = root / "shot.mp4", root / "music.wav"
            video.write_bytes(b"video")
            audio.write_bytes(b"audio")
            with self.assertRaisesRegex(OpenMotionExportError, "3.98"):
                export_openmotion_project(
                    root / "out",
                    shots=[{"source": video, "at": 0, "duration": 2}],
                    audio_tracks=[{
                        "source": audio, "kind": "music", "at": 0, "duration": 2, "volume": 4,
                    }],
                )

    def test_generates_hash_pinned_gsap_crossfade_for_real_overlap(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first.mp4", root / "second.mp4"
            first.write_bytes(b"first-video")
            second.write_bytes(b"second-video")
            result = export_openmotion_project(
                root / "out",
                shots=[
                    {
                        "id": "shot-001", "source": first, "at": 0, "duration": 2.5,
                        "transition_out_seconds": 0.5, "transition_label": "crossfade",
                    },
                    {
                        "id": "shot-002", "source": second, "at": 2.0, "duration": 2.5,
                        "transition_in_seconds": 0.5, "transition_label": "crossfade",
                    },
                ],
            )
            html_source = Path(result["index_html"]).read_text(encoding="utf-8")
            manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
            motion = Path(result["motion_md"]).read_text(encoding="utf-8")
            runtime = Path(result["project_dir"]) / "assets" / "vendor" / "gsap.min.js"
            license_file = Path(result["project_dir"]) / "assets" / "vendor" / "GSAP-LICENSE.txt"

            self.assertIn('<script src="assets/vendor/gsap.min.js"></script>', html_source)
            self.assertIn("const tl = gsap.timeline({ paused: true });", html_source)
            self.assertIn('window.__timelines["muse-main"] = tl;', html_source)
            self.assertIn('tl.fromTo("#video-002", { opacity: 0 }, { opacity: 1, duration: 0.500, ease: "none" }, 2.000);', html_source)
            self.assertNotIn("data-no-timeline", html_source)
            self.assertNotIn("data-transition-label", html_source)
            self.assertNotIn("data-muse-transition-in", html_source)
            self.assertNotIn("data-muse-transition-out", html_source)
            self.assertTrue(runtime.is_file())
            self.assertTrue(license_file.is_file())
            self.assertEqual(hashlib.sha256(runtime.read_bytes()).hexdigest(), GSAP_RUNTIME_SHA256)
            self.assertEqual(manifest["transitions"][0]["type"], "crossfade")
            self.assertEqual(manifest["transitions"][0]["implementation"], "gsap_opacity")
            self.assertEqual(manifest["transitions"][0]["start_seconds"], 2.0)
            self.assertEqual(manifest["transitions"][0]["duration_seconds"], 0.5)
            self.assertEqual(manifest["transitions"][0]["overlap_seconds"], 0.5)
            self.assertTrue(manifest["transition_visuals_applied"])
            self.assertEqual(manifest["transition_visuals_status"], "gsap_timeline_generated_pending_studio_render")
            self.assertEqual(manifest["transition_runtime"]["sha256"], GSAP_RUNTIME_SHA256)
            self.assertEqual(result["gsap_runtime_version"], "3.15.0")
            self.assertEqual(result["transition_count"], 1)
            self.assertIn("GSAP opacity crossfade", motion)
            self.assertIn("not emitted", motion)
            runtime_record = next(item for item in manifest["assets"] if item["role"] == "runtime")
            self.assertEqual(runtime_record["sha256"], GSAP_RUNTIME_SHA256)
            self.assertEqual(runtime_record["bytes"], runtime.stat().st_size)

    def test_rejects_transition_metadata_without_adjacent_overlap(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first.mp4", root / "second.mp4"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            with self.assertRaisesRegex(OpenMotionExportError, "requires overlapping adjacent shots"):
                export_openmotion_project(
                    root / "out",
                    shots=[
                        {"source": first, "at": 0, "duration": 2, "transition_out_seconds": 0.5},
                        {"source": second, "at": 2, "duration": 2, "transition_in_seconds": 0.5},
                    ],
                )

    def test_rejects_unverified_transition_type(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first.mp4", root / "second.mp4"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            with self.assertRaisesRegex(OpenMotionExportError, "only the verified crossfade"):
                export_openmotion_project(
                    root / "out",
                    shots=[
                        {
                            "source": first, "at": 0, "duration": 2.5,
                            "transition_out_seconds": 0.5, "transition_label": "wipe",
                        },
                        {
                            "source": second, "at": 2, "duration": 2.5,
                            "transition_in_seconds": 0.5, "transition_label": "wipe",
                        },
                    ],
                )

    def test_fails_closed_when_pinned_gsap_runtime_is_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first.mp4", root / "second.mp4"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            with patch("muse.openmotion_adapter.GSAP_RUNTIME_PATH", root / "missing-gsap.min.js"):
                with self.assertRaises(OpenMotionExportError):
                    export_openmotion_project(
                        root / "out",
                        shots=[
                            {"source": first, "at": 0, "duration": 2.5, "transition_out_seconds": 0.5},
                            {"source": second, "at": 2, "duration": 2.5, "transition_in_seconds": 0.5},
                        ],
                    )


if __name__ == "__main__":
    unittest.main()
