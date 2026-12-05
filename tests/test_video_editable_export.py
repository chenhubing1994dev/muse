from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from tests.media_fixtures import minimal_mp4_bytes
from types import SimpleNamespace
from unittest.mock import patch

from muse.video_editable_export import (
    VideoEditableExportError,
    export_verified_video_product,
)
from muse.video_product_builder import VideoProductBuilder


class VideoEditableExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.builder = VideoProductBuilder(self.root)
        self.source = self.root / "wan-final.mp4"
        self.source.write_bytes(minimal_mp4_bytes(width=832, height=480, fps=24, duration=5.0, audio=True))
        self.voice = self.root / "voiceover.wav"
        self.voice.write_bytes(b"RIFFvoice-fixture")
        self.music = self.root / "background.wav"
        self.music.write_bytes(b"RIFFmusic-fixture")
        self.subtitles = self.root / "subtitles.srt"
        self.subtitles.write_text(
            "1\n00:00:00,250 --> 00:00:01,500\n第一句粤语旁白。\n\n"
            "2\n00:00:02,000 --> 00:00:03,250\n第二句，继续讲解。\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def _inventory(self):
        return SimpleNamespace(tools=(
            SimpleNamespace(tool_id="ffmpeg", executable="ffmpeg"),
            SimpleNamespace(tool_id="ffprobe", executable="ffprobe"),
        ))

    def _build_product(self, *, include_scene_assets: bool = True, pre_rendered_motion=None):
        def mux(arguments, **kwargs):
            command = list(arguments)
            if "-f" in command and command[command.index("-f") + 1] == "null":
                return SimpleNamespace(returncode=0, stderr=(
                    "{\n"
                    "  \"input_i\": \"-24.50\", \"input_tp\": \"-9.20\", "
                    "\"input_lra\": \"6.10\", \"input_thresh\": \"-35.00\", "
                    "\"target_offset\": \"0.40\"\n}"
                ))
            Path(command[-1]).write_bytes(minimal_mp4_bytes(width=832, height=480, fps=24, duration=5.0, audio=True))
            return SimpleNamespace(returncode=0, stderr="")

        def inspect(path, **kwargs):
            return {
                "schema_version": 1,
                "status": "passed",
                "path": "video.mp4",
                "artifact_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                "warnings": [],
                "metadata": {
                    "duration_seconds": 5.0, "width": 832, "height": 480,
                    "fps": 24.0, "audio_codecs": ["aac"],
                    "file_bytes": Path(path).stat().st_size,
                },
            }

        scene_durations = [3.0, 2.5] if pre_rendered_motion is not None else [2.5, 2.5]
        scene_paths = []
        scene_records = []
        for index, (prompt, duration) in enumerate(zip(
            ("城市夜景，缓慢推进", "霓虹街道，平稳横移"), scene_durations,
        ), start=1):
            scene_path = self.root / f"scene-{index:02d}.mp4"
            scene_path.write_bytes(minimal_mp4_bytes(width=832, height=480, fps=24, duration=duration, audio=False, hue=index * 120))
            scene_paths.append(scene_path)
            scene_records.append({
                "order": index, "prompt": prompt, "seed": 1233 + index,
                "source_file": scene_path.name, "duration_seconds": duration,
                "frames": int(duration * 24), "width": 832, "height": 480, "fps": 24.0,
            })

        package_options = {
            "scene_records": scene_records,
            "narration_path": self.voice,
            "narration_script": "第一句粤语旁白。第二句，继续讲解。",
            "subtitle_path": self.subtitles,
            "background_music_path": self.music,
        }
        if include_scene_assets:
            package_options["scene_asset_paths"] = scene_paths
        if pre_rendered_motion is not None:
            package_options["pre_rendered_motion"] = pre_rendered_motion

        with (
            patch("muse.video_product_builder.discover_media_tools", return_value=self._inventory()),
            patch("muse.video_product_builder._probe_media_duration_seconds", side_effect=[5.0, 4.0]),
            patch("muse.video_product_builder.subprocess.run", side_effect=mux),
            patch("muse.video_product_builder._inspect_product_video", side_effect=inspect),
            patch.object(self.builder, "_record_creator_artifact", side_effect=lambda result, **kwargs: result),
        ):
            return self.builder.package_generated_clip(
                "粤语产品演示", "一段有镜头切换的城市夜景讲解",
                self.source,
                generation_metadata={
                    "status": "completed", "model": "Wan 2.1 T2V 1.3B",
                    "width": 832, "height": 480, "fps": 24,
                    "duration_seconds": 5.0, "seed": 1234,
                },
                **package_options,
            )

    def test_exports_integrity_verified_product_as_muted_video_and_separate_tracks(self):
        product = self._build_product()
        verified = VideoProductBuilder.verify_path(
            self.root / "data" / "products", product["initiative_id"], product["version_id"],
        )
        self.assertTrue(verified["validated"])

        output = self.root / "editable" / "openfilm-project"
        result = export_verified_video_product(
            self.root / "data" / "products", product["initiative_id"], product["version_id"], output,
        )

        self.assertEqual(result["status"], "exported")
        self.assertEqual(result["resolution"], "832x480")
        self.assertEqual(result["fps"], 24)
        self.assertEqual(result["subtitle_cue_count"], 2)
        self.assertEqual(result["audio_tracks"], ["narration", "music"])
        self.assertFalse(result["publication_approved"])
        film = Path(result["film_html"]).read_text(encoding="utf-8")
        self.assertIn('<video ', film)
        self.assertIn('volume="0.000"', film)
        self.assertEqual(film.count("<audio "), 2)
        self.assertIn("subtitle-001.html", film)
        self.assertIn("subtitle-002.html", film)

        manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest["source_product"]["initiative_id"], product["initiative_id"])
        self.assertEqual(manifest["source_product"]["version_id"], product["version_id"])
        self.assertEqual(manifest["subtitle_cue_count"], 2)
        self.assertIn("does not recreate", manifest["mix_note"])

        with zipfile.ZipFile(result["project_zip"]) as archive:
            self.assertIsNone(archive.testzip())
            names = set(archive.namelist())
            self.assertIn("film.html", names)
            self.assertIn("muse-openfilm-manifest.json", names)
            manifest_assets = json.loads(archive.read("muse-openfilm-manifest.json"))["assets"]
            self.assertEqual({item["role"] for item in manifest_assets}, {"footage", "narration", "music"})
            self.assertIn("pages/subtitle-002.html", names)

    def test_preserves_embedded_audio_when_product_has_no_separate_audio_assets(self):
        def inspect(path, **kwargs):
            return {
                "schema_version": 1, "status": "passed", "path": "video.mp4",
                "artifact_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                "warnings": [],
                "metadata": {
                    "duration_seconds": 5.0, "width": 832, "height": 480,
                    "fps": 24.0, "audio_codecs": ["aac"],
                    "file_bytes": Path(path).stat().st_size,
                },
            }

        with (
            patch("muse.video_product_builder.discover_media_tools", return_value=self._inventory()),
            patch("muse.video_product_builder._inspect_product_video", side_effect=inspect),
            patch.object(self.builder, "_record_creator_artifact", side_effect=lambda result, **kwargs: result),
        ):
            product = self.builder.package_generated_clip(
                "原生音频视频", "保留原始视频声音", self.source,
                generation_metadata={
                    "status": "completed", "model": "Wan 2.1 T2V 1.3B",
                    "width": 832, "height": 480, "fps": 24,
                    "duration_seconds": 5.0, "has_audio": True,
                },
            )
        result = export_verified_video_product(
            self.root / "data" / "products", product["initiative_id"], product["version_id"],
            self.root / "editable" / "video-only",
        )
        film = Path(result["film_html"]).read_text(encoding="utf-8")
        self.assertEqual(result["audio_tracks"], [])
        self.assertIn('volume="1.000"', film)
        self.assertNotIn("<audio ", film)

    def test_rejects_source_artifact_changed_after_integrity_verification(self):
        product = self._build_product()
        original_verify = VideoProductBuilder.verify_path

        def verify_then_mutate(products_root, initiative_id, version):
            result = original_verify(products_root, initiative_id, version)
            video = Path(products_root) / initiative_id / version / "video.mp4"
            video.write_bytes(video.read_bytes() + b"changed-after-verify")
            return result

        output = self.root / "tamper-attempt"
        with patch.object(VideoProductBuilder, "verify_path", side_effect=verify_then_mutate):
            with self.assertRaisesRegex(VideoEditableExportError, "changed after verification: video.mp4"):
                export_verified_video_product(
                    self.root / "data" / "products", product["initiative_id"], product["version_id"], output,
                )
        self.assertFalse(output.exists())

    def test_rejects_product_that_did_not_pass_integrity_verification(self):
        output = self.root / "not-created"
        with patch("muse.video_editable_export.VideoProductBuilder.verify_path",
                   return_value={"validated": False}):
            with self.assertRaisesRegex(VideoEditableExportError, "integrity verification"):
                export_verified_video_product(self.root / "products", "a" * 32, "b" * 20, output)
        self.assertFalse(output.exists())



    def test_exports_verified_product_as_openmotion_native_project(self):
        product = self._build_product()
        output = self.root / "editable" / "openmotion-project"
        result = export_verified_video_product(
            self.root / "data" / "products", product["initiative_id"], product["version_id"],
            output, engine="openmotion",
        )

        self.assertEqual(result["status"], "exported")
        self.assertEqual(result["engine"], "openmotion")
        self.assertEqual(result["subtitle_cue_count"], 2)
        self.assertEqual(result["audio_tracks"], ["narration", "music"])
        self.assertFalse(result["publication_approved"])
        self.assertFalse(result["render_verified"])
        self.assertTrue(Path(result["index_html"]).is_file())
        self.assertTrue(Path(result["motion_md"]).is_file())

        source = Path(result["index_html"]).read_text(encoding="utf-8")
        self.assertIn('data-composition-id="muse-main"', source)
        self.assertIn('data-no-timeline', source)
        self.assertEqual(source.count("<video "), 2)
        self.assertIn('class="clip"', source)
        self.assertIn("第一句粤语旁白。", source)
        self.assertIn("第二句，继续讲解。", source)
        self.assertEqual(source.count("<audio "), 2)

        manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest["engine"], "openmotion")
        self.assertEqual(manifest["target_hyperframes_version"], "0.9.7")
        self.assertEqual(manifest["source_product"]["initiative_id"], product["initiative_id"])
        self.assertEqual(manifest["source_product"]["version_id"], product["version_id"])
        self.assertFalse(manifest["render_verified"])
        self.assertEqual(
            {item["role"] for item in manifest["assets"]},
            {"footage", "narration", "music"},
        )

        with zipfile.ZipFile(result["project_zip"]) as archive:
            self.assertIsNone(archive.testzip())
            names = set(archive.namelist())
            self.assertIn("index.html", names)
            self.assertIn("hyperframes.json", names)
            project_config = json.loads(archive.read("hyperframes.json"))
            self.assertEqual(project_config["paths"]["assets"], "assets")
            self.assertIn("Motion.md", names)
            self.assertIn("muse-openmotion-manifest.json", names)
            self.assertFalse(any(name.endswith("film.html") for name in names))

    def test_restores_remotion_overlaps_to_native_multi_shot_tracks(self):
        motion = {
            "status": "completed",
            "profile": "brand_scene_transitions",
            "renderer": "remotion",
            "scene_count": 2,
            "transition": "crossfade",            "scene_timeline": {
                "scene_timings": [
                    {
                        "scene_index": 1,
                        "timeline_start_seconds": 0.0,
                        "timeline_end_seconds": 3.0,
                        "duration_seconds": 3.0,
                        "transition_in_seconds": 0.0,
                        "transition_out_seconds": 0.5,
                    },
                    {
                        "scene_index": 2,
                        "timeline_start_seconds": 2.5,
                        "timeline_end_seconds": 5.0,
                        "duration_seconds": 2.5,
                        "transition_in_seconds": 0.5,
                        "transition_out_seconds": 0.0,
                    },
                ],
            },
        }
        product = self._build_product(pre_rendered_motion=motion)
        output = self.root / "editable" / "remotion-overlap-project"
        result = export_verified_video_product(
            self.root / "data" / "products", product["initiative_id"], product["version_id"],
            output, engine="openmotion",
        )

        source = Path(result["index_html"]).read_text(encoding="utf-8")
        self.assertEqual(source.count("<video "), 2)
        self.assertIn('data-start="0.000" data-duration="3.000"', source)
        self.assertIn('data-start="2.500" data-duration="2.500"', source)
        self.assertIn('<script src="assets/vendor/gsap.min.js"></script>', source)
        self.assertIn("const tl = gsap.timeline({ paused: true });", source)
        self.assertIn('window.__timelines["muse-main"] = tl;', source)
        self.assertIn('tl.fromTo("#video-002", { opacity: 0 }, { opacity: 1, duration: 0.500, ease: "none" }, 2.500);', source)
        self.assertNotIn("data-transition-label", source)
        self.assertNotIn("data-muse-transition-in=", source)
        self.assertNotIn("data-muse-transition-out=", source)
        self.assertTrue(result["transition_visuals_applied"])
        self.assertEqual(result["transition_count"], 1)
        self.assertIn("Transition in (s)", Path(result["motion_md"]).read_text(encoding="utf-8"))
        self.assertEqual(result["shot_count"], 2)
        self.assertEqual(result["shot_mapping_status"], "restored")

        manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(manifest["shot_mapping"]["status"], "restored")
        self.assertTrue(manifest["transition_visuals_applied"])
        self.assertEqual(manifest["transition_visuals_status"], "gsap_timeline_generated_pending_studio_render")
        self.assertEqual(manifest["transitions"][0]["implementation"], "gsap_opacity")
        self.assertTrue(manifest["shot_mapping"]["transition_visuals_applied"])
        with zipfile.ZipFile(result["project_zip"]) as archive:
            self.assertIn("assets/vendor/gsap.min.js", archive.namelist())
            self.assertIn("assets/vendor/GSAP-LICENSE.txt", archive.namelist())
        self.assertEqual(
            [shot["timeline_start_seconds"] for shot in manifest["shot_mapping"]["shots"]],
            [0.0, 2.5],
        )
        self.assertEqual(
            [shot["transition_in_seconds"] for shot in manifest["shot_mapping"]["shots"]],
            [0.0, 0.5],
        )

    def test_refuses_to_flatten_multiscene_product_without_archived_scene_assets(self):
        product = self._build_product(include_scene_assets=False)
        output = self.root / "editable" / "missing-scene-sources"
        with self.assertRaisesRegex(VideoEditableExportError, "multi-scene.*source assets"):
            export_verified_video_product(
                self.root / "data" / "products", product["initiative_id"], product["version_id"],
                output, engine="openmotion",
            )
        self.assertFalse(output.exists())
        self.assertFalse(output.with_name(output.name + ".zip").exists())

if __name__ == "__main__":
    unittest.main()
