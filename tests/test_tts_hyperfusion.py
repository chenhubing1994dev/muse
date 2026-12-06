from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from unittest.mock import patch

from muse.tts_hyperfusion import (
    AFFTDN_DEFAULTS,
    INDEX_CODE_REVISION,
    INDEX_MODEL_REVISION,
    SOULX_CODE_REVISION,
    SOULX_MODEL_REVISION,
    TTSHyperfusionError,
    build_afftdn_command,
    check_tts_publication_eligibility,
    probe_tts_engine,
    run_bounded_process,
    validate_index_parameters,
    validate_output_file,
    validate_reference_audio_record,
    validate_soulx_dialogue,
)
from muse.tts_index_mlx import synthesize_index_mlx
from muse.tts_soulx_podcast import synthesize_soulx_podcast


class TtsHyperfusionContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.index_license = self.root / "INDEX-WEIGHTS-LICENSE.md"
        self.index_license.write_text("index-model-license", encoding="utf-8")
        self.soulx_license = self.root / "LICENSE"
        self.soulx_license.write_text("Apache License Version 2.0", encoding="utf-8")
        self.ref = self.root / "reference.wav"
        self.ref.write_bytes(b"reference-audio-fixture")
        self.ref_sha = hashlib.sha256(self.ref.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def _probe(self, engine="index_mlx", **overrides):
        index = engine == "index_mlx"
        values = {
            "platform": "Darwin" if index else "Linux",
            "machine": "arm64" if index else "x86_64",
            "dependencies": (
                {"mlx", "numpy", "torch", "torchaudio", "transformers", "safetensors",
                 "omegaconf", "librosa", "soundfile"}
                if index else
                {"torch", "torchaudio", "triton", "transformers", "s3tokenizer",
                 "librosa", "diffusers", "accelerate"}
            ),
            "code_revision": INDEX_CODE_REVISION if index else SOULX_CODE_REVISION,
            "model_revision": INDEX_MODEL_REVISION if index else SOULX_MODEL_REVISION,
            "license_path": self.index_license if index else self.soulx_license,
            "cuda_available": True,
        }
        values.update(overrides)
        return probe_tts_engine(engine, **values)

    def test_index_adapter_direct_call_reports_unsupported_before_workspace_or_dependencies(self):
        with self.assertRaisesRegex(TTSHyperfusionError, "unsupported:.*Apple Silicon"):
            synthesize_index_mlx("hello", self.root / "out.wav", config={}, reference_audio={})

    def test_soulx_adapter_direct_call_reports_unsupported_before_workspace_or_dependencies(self):
        with self.assertRaisesRegex(TTSHyperfusionError, r"unsupported:.*Linux \+ CUDA"):
            synthesize_soulx_podcast({}, self.root / "out.wav", config={}, reference_audio_sources={})

    def test_index_mlx_is_unsupported_on_windows_even_with_dependencies(self):
        result = self._probe("index_mlx", platform="Windows", machine="AMD64")
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("Apple Silicon", " ".join(result["reasons"]))

    def test_soulx_is_unsupported_on_windows_amd(self):
        result = self._probe("soulx_podcast", platform="Windows", machine="AMD64", cuda_available=False)
        self.assertEqual(result["status"], "unsupported")
        self.assertTrue(result["reasons"])

    def test_missing_dependency_blocks_engine_readiness(self):
        result = self._probe("index_mlx", dependencies={"numpy"})
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(any("mlx" in reason for reason in result["reasons"]))

    def test_revision_mismatch_blocks_engine_readiness(self):
        result = self._probe("index_mlx", code_revision="0" * 40)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("code revision mismatch", " ".join(result["reasons"]))

    def test_missing_license_file_blocks_engine_readiness(self):
        result = self._probe("soulx_podcast", license_path=self.root / "MISSING-LICENSE")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("LICENSE", " ".join(result["reasons"]))

    def test_index_parameters_keep_zero_distinct_from_unset(self):
        resolved = validate_index_parameters({"emo_alpha": 0.0, "diffusion_steps": None})
        self.assertEqual(resolved["emo_alpha"], 0.0)
        self.assertIsNone(resolved["diffusion_steps"])

    def test_index_emo_alpha_out_of_range_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_index_parameters({"emo_alpha": 1.01})

    def test_index_diffusion_steps_must_be_positive(self):
        for steps in (0, -1):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                validate_index_parameters({"diffusion_steps": steps})

    def test_index_emotion_mixture_is_validated(self):
        values = validate_index_parameters({"emotion": "happy:0.6,sad:0.4", "emo_alpha": 0.25})
        self.assertEqual(values["emotion"], "happy:0.6,sad:0.4")
        with self.assertRaises(ValueError):
            validate_index_parameters({"emotion": "happy:0.8,sad:0.4"})

    def test_index_rejects_nonexistent_fp16_quantize_flag(self):
        with self.assertRaises(ValueError):
            validate_index_parameters({"quantize": "fp16"})

    def test_reference_audio_record_requires_declared_authorization(self):
        with self.assertRaises(ValueError):
            validate_reference_audio_record({
                "path": str(self.ref), "sha256": self.ref_sha,
                "source_description": "User-supplied voice sample",
            })

    def test_reference_audio_record_requires_user_authorized_declaration(self):
        with self.assertRaises(PermissionError):
            validate_reference_audio_record({
                "path": str(self.ref), "sha256": self.ref_sha,
                "source_description": "User-supplied voice sample",
                "authorization_status": "unknown",
            })

    def test_reference_audio_sha256_mismatch_fails_closed(self):
        with self.assertRaises(ValueError):
            validate_reference_audio_record({
                "path": str(self.ref), "sha256": "0" * 64,
                "source_description": "User-supplied voice sample",
                "authorization_status": "authorized",
            })

    def test_reference_audio_valid_record_is_hash_bound(self):
        result = validate_reference_audio_record({
            "path": str(self.ref), "sha256": self.ref_sha,
            "source_description": "User-supplied voice sample",
            "authorization_status": "authorized",
        })
        self.assertEqual(result["sha256"], self.ref_sha)
        self.assertEqual(result["authorization_status"], "authorized")
        self.assertTrue(result["authorization_is_self_declared"])

    def test_afftdn_command_uses_local_defaults_and_literal_argv(self):
        command = build_afftdn_command(
            "D:/tools/ffmpeg.exe", self.ref, self.root / "output with space.wav"
        )
        self.assertEqual(command[0], "D:/tools/ffmpeg.exe")
        self.assertIn("-af", command)
        filter_value = command[command.index("-af") + 1]
        self.assertIn("nr=12", filter_value)
        self.assertIn("nf=-50", filter_value)
        self.assertNotIn(";", filter_value)
        self.assertEqual(AFFTDN_DEFAULTS["calibration_status"], "uncalibrated")

    def test_afftdn_rejects_filter_injection(self):
        with self.assertRaises(ValueError):
            build_afftdn_command("ffmpeg", self.ref, self.root / "out.wav",
                                 {"nr": "12; -i evil.wav"})

    def test_output_size_limit_is_enforced(self):
        with self.assertRaises(ValueError):
            validate_output_file(self.ref, max_bytes=3)

    def test_soulx_dialogue_rejects_unknown_speaker_and_unknown_tag(self):
        speaker = {"prompt_text": "hello", "prompt_audio": str(self.ref),
                   "dialect_prompt": "<|Yue|>hello"}
        with self.assertRaises(ValueError):
            validate_soulx_dialogue({
                "speakers": {"S1": speaker}, "text": [["S2", "unknown speaker"]],
            })
        with self.assertRaises(ValueError):
            validate_soulx_dialogue({
                "speakers": {"S1": speaker}, "text": [["S1", "<|evil|>bad tag"]],
            })

    def test_soulx_dialect_checkpoint_revision_is_selected_explicitly(self):
        from muse.tts_hyperfusion import SOULX_DIALECT_MODEL_REVISION
        result = probe_tts_engine(
            "soulx_podcast", model_variant="dialect", platform="Linux", machine="x86_64",
            dependencies={"torch", "torchaudio", "triton", "transformers", "s3tokenizer", "librosa", "diffusers", "accelerate"},
            code_revision=SOULX_CODE_REVISION, model_revision=SOULX_DIALECT_MODEL_REVISION,
            license_path=self.soulx_license, cuda_available=True,
        )
        self.assertEqual(result["status"], "ready")

    def test_soulx_dialogue_accepts_multispeaker_yue_and_paralinguistic_tags(self):
        result = validate_soulx_dialogue({
            "speakers": {
                "S1": {"prompt_audio": str(self.ref), "prompt_text": "你好",
                       "dialect_prompt": "<|Yue|>你好"},
                "S2": {"prompt_audio": str(self.ref), "prompt_text": "hello",
                       "dialect_prompt": ""},
            },
            "text": [["S1", "<|Yue|>大家好<|laughter|>"], ["S2", "hello<|sigh|>"]],
        })
        self.assertEqual(len(result["speakers"]), 2)
        self.assertEqual(len(result["text"]), 2)

    def test_noncommercial_tts_is_blocked_without_written_bilibili_authorization(self):
        result = check_tts_publication_eligibility({
            "engine": "index_mlx", "license": "index-model-license",
            "non_commercial": True, "model_revision": INDEX_MODEL_REVISION,
        })
        self.assertFalse(result["publish_eligible"])
        self.assertIn("written", " ".join(result["blockers"]).lower())

    def test_noncommercial_tts_requires_matching_written_authorization_hash(self):
        approval = self.root / "bilibili-authorization.txt"
        approval.write_text("Bilibili written commercial authorization", encoding="utf-8")
        digest = hashlib.sha256(approval.read_bytes()).hexdigest()
        result = check_tts_publication_eligibility({
            "engine": "index_mlx", "license": "index-model-license",
            "non_commercial": True, "model_revision": INDEX_MODEL_REVISION,
            "written_authorization": {
                "path": str(approval), "sha256": digest, "issuer": "Bilibili",
                "scope": "commercial_use", "model_revision": INDEX_MODEL_REVISION,
            },
        })
        self.assertTrue(result["publish_eligible"])

    def test_written_authorization_hash_mismatch_is_blocked(self):
        approval = self.root / "bilibili-authorization.txt"
        approval.write_text("Bilibili written commercial authorization", encoding="utf-8")
        result = check_tts_publication_eligibility({
            "license": "index-model-license", "model_revision": INDEX_MODEL_REVISION,
            "written_authorization": {
                "path": str(approval), "sha256": "0" * 64, "issuer": "Bilibili",
                "scope": "commercial_use", "model_revision": INDEX_MODEL_REVISION,
            },
        })
        self.assertFalse(result["publish_eligible"])

    def test_unknown_license_is_blocked(self):
        result = check_tts_publication_eligibility({"license": "unknown"})
        self.assertFalse(result["publish_eligible"])

    def test_bounded_process_timeout_is_reported(self):
        class SlowProcess:
            returncode = None

            def communicate(self, timeout=None):
                if timeout is None:
                    return b"", b""
                raise __import__("subprocess").TimeoutExpired("child", timeout)
            def kill(self):
                self.returncode = -9

        with self.assertRaises(TimeoutError):
            run_bounded_process(["child.exe"], timeout_seconds=0.001,
                                popen_factory=lambda *args, **kwargs: SlowProcess())

    def test_bounded_process_cancellation_is_reported(self):
        class RunningProcess:
            returncode = None

            def communicate(self, timeout=None):
                return b"", b""

            def terminate(self):
                self.returncode = -15

            def kill(self):
                self.returncode = -9

        with self.assertRaises(TTSHyperfusionError):
            run_bounded_process(["child.exe"], timeout_seconds=1,
                                cancelled=lambda: True,
                                popen_factory=lambda *args, **kwargs: RunningProcess())


if __name__ == "__main__":
    unittest.main()
