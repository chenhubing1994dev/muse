"""Regression & integration tests for Muse Wanxiang Fusion (P0-P4).

Covers:
1. One-click video production via MuseCommander (SRT alignment, fail-closed QA, packaging, experience write-back)
2. Standardized CapabilityRegistry lifecycle & fail-closed promotion rules
3. Commander-governed Autoresearch loop (KEEP, DISCARD, failed-run retention, proposal-only promotion)
4. Status API display-safe capability lifecycle projection
"""
from __future__ import annotations

import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from muse.autoresearch_runner import probe_amd_local_runtime, run_autoresearch_experiment_via_commander
from muse.capabilities import CapabilityRegistry, sync_muse_builtin_capabilities
from muse.media import discover_media_tools
from muse.one_click_video import (
    HUMAN_REVIEW_CONFIRMATION_PHRASE,
    HUMAN_REVIEW_HEADER_NAME,
    HUMAN_REVIEW_HMAC_ALGORITHM,
    HUMAN_REVIEW_PASSPHRASE_MIN_LEN,
    HUMAN_REVIEW_SCRYPT_N,
    approve_human_review_interactive,
    build_default_scenes,
    build_srt_from_segments,
    default_human_review_passphrase_path,
    get_passphrase_file_fingerprint,
    hash_human_review_passphrase,
    run_one_click_video_via_commander,
    save_human_review_passphrase_hash,
    set_human_review_passphrase_interactive,
    submit_human_review,
    verify_human_review_binding,
    verify_human_review_passphrase,
    verify_publish_authorization_interactive,
)
from muse.resource_governor import HostResourceSnapshot, ResourcePolicy, probe_host_resources
from muse.status_api import build_capabilities, build_products, build_system_dashboard, create_status_server
from muse.video_product_builder import VideoProductBuilder, VideoProductError
from muse.workflow_c import approve_publish, build_handlers as build_workflow_c_handlers, run_workflow_c


def _write_synthetic_speech_wav(path: Path, *, duration_seconds: float = 4.5, sample_rate: int = 48_000) -> Path:
    """Create a clean 48 kHz mono 16-bit PCM WAV for deterministic offline unit tests."""
    n_frames = int(sample_rate * duration_seconds)
    samples = bytearray()
    for i in range(n_frames):
        t = i / sample_rate
        # Modulated multi-harmonic tone so EBU R128 loudness & silence detection observe real signal
        env = 0.55 * (0.65 + 0.35 * math.sin(2.0 * math.pi * 3.0 * t))
        val = env * (0.6 * math.sin(2.0 * math.pi * 240.0 * t) + 0.4 * math.sin(2.0 * math.pi * 480.0 * t))
        pcm = max(-32767, min(32767, int(val * 24000)))
        samples.extend(struct.pack("<h", pcm))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(samples))
    return path


class WanxiangCapabilityLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "capabilities.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_standard_capability_lifecycle_and_fail_closed_promotion(self) -> None:
        with CapabilityRegistry(self.db) as reg:
            item = reg.register_standard_capability(
                capability_id="muse.test.cap",
                domain="video",
                name="Test Capability",
                description="Verifies lifecycle progression",
                version="1.2.3",
                risk_level="medium",
                lifecycle_stage="registered",
                health_status="unknown",
                executable="C:/secret/private_tool.exe",
            )
            self.assertEqual(item["status"], "unverified")
            # Cannot promote to runnable or production when health is not healthy
            with self.assertRaises(ValueError):
                reg.promote_lifecycle("muse.test.cap", "runnable", reason="no health check")
            with self.assertRaises(ValueError):
                reg.promote_lifecycle("muse.test.cap", "production", reason="no test or health")

            # Health check alone allows runnable, still blocks production
            reg.record_health_check("muse.test.cap", health_status="healthy", detail="probe ok")
            reg.promote_lifecycle("muse.test.cap", "runnable", reason="probe ok")
            with self.assertRaises(ValueError):
                reg.promote_lifecycle("muse.test.cap", "production", reason="no test yet")

            # Passing test unlocks production
            reg.record_test_result("muse.test.cap", passed=True, test_command="pytest", detail="10 passed")
            promoted = reg.promote_lifecycle("muse.test.cap", "production", reason="verified")
            self.assertEqual(promoted["status"], "ready")
            self.assertEqual(promoted["metadata"]["contract"]["lifecycle_stage"], "production")

            summary = reg.lifecycle_summary()
            self.assertEqual(summary["total"], 1)
            self.assertEqual(summary["by_lifecycle_stage"]["production"], 1)
            self.assertEqual(summary["by_health_status"]["healthy"], 1)

        # Status API hides executable path while exposing display-safe lifecycle fields
        exposed = build_capabilities(self.db)
        self.assertEqual(len(exposed), 1)
        self.assertEqual(exposed[0]["lifecycle_stage"], "production")
        self.assertEqual(exposed[0]["health_status"], "healthy")
        self.assertTrue(exposed[0]["last_test_passed"])
        self.assertNotIn("C:/secret", json.dumps(exposed))

        dash = build_system_dashboard(self.temp.name, capability_db=self.db)
        self.assertEqual(dash["local_capabilities"]["lifecycle_summary"]["by_lifecycle_stage"]["production"], 1)


class WanxiangAutoresearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_autoresearch_keep_and_discard_via_commander(self) -> None:
        hw = probe_amd_local_runtime(self.ws)
        self.assertGreaterEqual(hw["logical_cpu_count"], 1)

        baseline = 'import json\nprint(json.dumps({"latency_ms": 100.0, "accuracy": 0.95}))\n'
        improved = 'import json\nprint(json.dumps({"latency_ms": 60.0, "accuracy": 0.96}))\n'
        regressed = 'import json\nprint(json.dumps({"latency_ms": 140.0, "accuracy": 0.80}))\n'

        keep_res = run_autoresearch_experiment_via_commander(
            self.ws,
            title="Test Keep Optimization",
            hypothesis="Candidate reduces latency",
            baseline_script=baseline,
            candidate_script=improved,
            objective_metric="latency_ms",
            direction="minimize",
            minimum_improvement=10.0,
            guardrails={"accuracy": {"direction": "maximize", "max_relative_regression": 0.02}},
            approved_by="user:local-owner",
            auto_approve=True,
        )
        self.assertTrue(keep_res["ok"])
        self.assertEqual(keep_res["result"]["decision"], "keep")
        self.assertIsNotNone(keep_res["result"]["proposal_id"])
        self.assertTrue(keep_res["receipts"]["ok"])

        discard_res = run_autoresearch_experiment_via_commander(
            self.ws,
            title="Test Discard Regression",
            hypothesis="Regressed candidate must be discarded",
            baseline_script=baseline,
            candidate_script=regressed,
            objective_metric="latency_ms",
            direction="minimize",
            minimum_improvement=10.0,
            guardrails={"accuracy": {"direction": "maximize", "max_relative_regression": 0.02}},
            approved_by="user:local-owner",
            auto_approve=True,
        )
        self.assertTrue(discard_res["ok"])
        self.assertEqual(discard_res["result"]["decision"], "discard")
        self.assertIsNone(discard_res["result"]["proposal_id"])


class WanxiangOneClickVideoTests(unittest.TestCase):
    def test_srt_builder_and_default_scenes(self) -> None:
        scenes = build_default_scenes("本地 AI 操作系統", platform="douyin", language="zh-HK")
        self.assertEqual(len(scenes), 3)
        srt = build_srt_from_segments([
            {"start_seconds": 0.0, "end_seconds": 1.5, "text": "第一句"},
            {"start_seconds": 1.5, "end_seconds": 3.25, "text": "第二句"},
        ])
        self.assertIn("00:00:00,000 --> 00:00:01,500", srt)
        self.assertIn("00:00:01,500 --> 00:00:03,250", srt)

    def test_one_click_video_pipeline_with_deterministic_audio(self) -> None:
        inv = discover_media_tools()
        if not any(t.tool_id == "ffmpeg" for t in inv.tools):
            self.skipTest("ffmpeg not installed in this environment")

        def fake_synth(segments, output_path, **kwargs):
            _write_synthetic_speech_wav(Path(output_path), duration_seconds=4.5)
            return {
                "status": "completed",
                "engine": "test-synthetic-pcm",
                "model_repo": "muse/test-fixture",
                "model_revision": "0000000000000000000000000000000000000000",
                "license": "Apache-2.0",
                "segments": [
                    {"start_seconds": 0.0, "end_seconds": 1.5, "duration_seconds": 1.5},
                    {"start_seconds": 1.5, "end_seconds": 3.0, "duration_seconds": 1.5},
                    {"start_seconds": 3.0, "end_seconds": 4.5, "duration_seconds": 1.5},
                ],
            }

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            res = run_one_click_video_via_commander(
                ws,
                topic="Unit Test Video Pipeline",
                platform="douyin",
                language="zh-HK",
                narration_synthesizer=fake_synth,
            )
            self.assertTrue(res["ok"], f"Pipeline failed: {res}")
            self.assertTrue(res["qa"]["passed"])
            self.assertTrue(res["qa"]["subjective_review_required"])
            self.assertTrue(Path(res["product"]["video_path"]).is_file())
            self.assertTrue(Path(res["product"]["zip_path"]).is_file())
            self.assertEqual(res["experience"]["memory_track"], "agent")
            self.assertTrue(res["receipts"]["ok"])

            # Task 1: Review package generated, ready_to_publish stays False until explicit human approval
            rev_pkg = res["product"]["review_package"]
            self.assertTrue(Path(rev_pkg["review_package_json"]).is_file())
            self.assertTrue(Path(rev_pkg["checklist_md"]).is_file())
            self.assertTrue(Path(rev_pkg["voiceover_wav"]).is_file())

            products_root = ws / "data" / "products"
            init_id = res["product"]["initiative_id"]
            ver_id = res["product"]["version_id"]

            before_rows = build_products(products_root)
            self.assertEqual(len(before_rows), 1)
            self.assertFalse(before_rows[0]["quality_gate"]["ready_to_publish"])
            self.assertEqual(before_rows[0]["human_review"]["status"], "pending")
            self.assertFalse(before_rows[0]["human_review"]["approved"])
            self.assertTrue(before_rows[0]["human_review"]["review_package_ready"])
            # Ensure no host absolute paths leak in whitelisted Status API projection
            self.assertNotIn(str(ws), json.dumps(before_rows[0]))

            # Agent actor is rejected (fail-closed)
            with self.assertRaises(PermissionError):
                submit_human_review(
                    products_root, init_id, ver_id,
                    reviewer="agent:auto-approver",
                    decision="approved",
                    confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                    passphrase="test-owner-passphrase-2026",
                    test_fixture=True,
                )

            # Wrong confirmation phrase is rejected
            with self.assertRaises(ValueError):
                submit_human_review(
                    products_root, init_id, ver_id,
                    reviewer="user:alice",
                    decision="approved",
                    confirmation="WRONG",
                    passphrase="test-owner-passphrase-2026",
                    test_fixture=True,
                )

            # Missing local passphrase store is rejected (fail-closed)
            with self.assertRaises(PermissionError):
                submit_human_review(
                    products_root, init_id, ver_id,
                    reviewer="user:alice",
                    decision="approved",
                    confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                    passphrase="test-owner-passphrase-2026",
                    test_fixture=True,
                )

            # Configure isolated temp passphrase store for this unit test only
            test_passphrase = "unit-test-owner-secret-2026"
            save_human_review_passphrase_hash(default_human_review_passphrase_path(products_root), test_passphrase)

            # Live Status API HTTP check for GET human-review + POST human-review/approve
            import threading
            import urllib.error
            import urllib.request

            server, token = create_status_server(
                task_db=ws / "data" / "commander" / "tasks.sqlite3",
                progress_db=ws / "data" / "commander" / "progress.sqlite3",
                capability_db=ws / "data" / "capabilities.sqlite3",
                products_dir=products_root,
                port=0,
                enable_http_human_review_approve=True,
            )
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                base = f"http://127.0.0.1:{port}"
                req_get = urllib.request.Request(
                    f"{base}/api/v1/products/{init_id}/{ver_id}/human-review",
                    headers={"Authorization": f"Bearer {token}"},
                )
                with opener.open(req_get, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertFalse(body["ready_to_publish"])
                    self.assertIn("video", body["artifacts"])
                    self.assertIn("subtitles", body["artifacts"])
                    self.assertIn("voiceover", body["artifacts"])
                    self.assertGreaterEqual(len(body["checklist"]), 5)

                # Agent POST returns 403
                req_agent = urllib.request.Request(
                    f"{base}/api/v1/products/{init_id}/{ver_id}/human-review/approve",
                    data=json.dumps({
                        "reviewer": "agent:bot",
                        "decision": "approved",
                        "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                        "passphrase": test_passphrase,
                        "test_fixture": True,
                    }).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                    opener.open(req_agent, timeout=5)
                self.assertEqual(ctx_err.exception.code, 403)

                # Test-fixture POST returns 200 but does NOT unlock real ready_to_publish
                req_fixture = urllib.request.Request(
                    f"{base}/api/v1/products/{init_id}/{ver_id}/human-review/approve",
                    data=json.dumps({
                        "reviewer": "user:owner",
                        "decision": "approved",
                        "notes": "Test fixture verification",
                        "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                        "passphrase": test_passphrase,
                        "test_fixture": True,
                        "checklist_checked": ["visual_composition_and_aesthetics"],
                    }).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                    method="POST",
                )
                with opener.open(req_fixture, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    fixture_body = json.loads(resp.read().decode("utf-8"))
                    self.assertFalse(fixture_body["ready_to_publish"])
                    self.assertTrue(fixture_body["test_fixture"])
                    self.assertFalse(fixture_body["human_review"]["real_human_approved"])
                    self.assertTrue(fixture_body["human_review"]["passphrase_verified"])

                # Real human POST (test_fixture=False) with valid scrypt passphrase unlocks ready_to_publish=True
                req_human = urllib.request.Request(
                    f"{base}/api/v1/products/{init_id}/{ver_id}/human-review/approve",
                    data=json.dumps({
                        "reviewer": "user:owner",
                        "decision": "approved",
                        "notes": "Visuals and Cantonese audio verified",
                        "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                        "passphrase": test_passphrase,
                        "test_fixture": False,
                        "checklist_checked": ["visual_composition_and_aesthetics", "cantonese_pronunciation_naturalness"],
                    }).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                    method="POST",
                )
                with opener.open(req_human, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    approved_body = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(approved_body["ready_to_publish"])
                    self.assertFalse(approved_body["test_fixture"])
                    self.assertEqual(approved_body["human_review"]["reviewer"], "user:owner")
                    self.assertEqual(approved_body["human_review"]["decision"], "approved")
                    self.assertTrue(approved_body["human_review"]["passphrase_verified"])
                    self.assertIsNotNone(approved_body["human_review"]["reviewed_at"])
            finally:
                server.shutdown()
                server.server_close()

            after_rows = build_products(products_root)
            self.assertTrue(after_rows[0]["quality_gate"]["ready_to_publish"])
            self.assertTrue(after_rows[0]["human_review"]["approved"])
            self.assertTrue(after_rows[0]["human_review"]["hash_binding_valid"])
            self.assertEqual(after_rows[0]["human_review"]["reviewer"], "user:owner")

    def test_comfyui_shot_source_success_and_pil_fallback_both_pass_same_qa_gate(self) -> None:
        inv = discover_media_tools()
        if not any(t.tool_id == "ffmpeg" for t in inv.tools):
            self.skipTest("ffmpeg not installed in this environment")

        from PIL import Image

        def fake_synth(segments, output_path, **kwargs):
            _write_synthetic_speech_wav(Path(output_path), duration_seconds=3.6)
            return {
                "status": "completed",
                "engine": "test-synthetic-pcm",
                "model_repo": "muse/test-fixture",
                "model_revision": "0000000000000000000000000000000000000000",
                "license": "Apache-2.0",
                "segments": [
                    {"start_seconds": 0.0, "end_seconds": 1.2, "duration_seconds": 1.2},
                    {"start_seconds": 1.2, "end_seconds": 2.4, "duration_seconds": 1.2},
                    {"start_seconds": 2.4, "end_seconds": 3.6, "duration_seconds": 1.2},
                ],
            }

        def fake_comfy_ok(*, output_png: Path, width: int, height: int, **kwargs) -> Path:
            output_png.parent.mkdir(parents=True, exist_ok=True)
            # Non-flat gradient image so video QA has zero black/freeze warnings
            img = Image.new("RGB", (width, height), (36, 48, 72))
            img.save(output_png, format="PNG")
            return output_png

        def fake_comfy_fail(**kwargs) -> Path:
            raise RuntimeError("simulated ComfyUI OOM / missing checkpoint")

        with tempfile.TemporaryDirectory() as tmp:
            ws_ok = Path(tmp) / "ok"
            res_ok = run_one_click_video_via_commander(
                ws_ok,
                topic="ComfyUI Shot Source OK",
                platform="douyin",
                language="zh-HK",
                narration_synthesizer=fake_synth,
                shot_source="comfyui",
                comfyui_shot_renderer=fake_comfy_ok,
            )
            self.assertTrue(res_ok["ok"], f"ComfyUI shot path failed: {res_ok}")
            self.assertTrue(res_ok["qa"]["passed"])
            self.assertTrue(all(s["actual_source"] == "comfyui" for s in res_ok["product"]["scene_sources"]))

            ws_fb = Path(tmp) / "fb"
            res_fb = run_one_click_video_via_commander(
                ws_fb,
                topic="ComfyUI Fallback To PIL",
                platform="douyin",
                language="zh-HK",
                narration_synthesizer=fake_synth,
                shot_source="comfyui",
                comfyui_shot_renderer=fake_comfy_fail,
            )
            self.assertTrue(res_fb["ok"], f"PIL fallback path failed: {res_fb}")
            self.assertTrue(res_fb["qa"]["passed"])
            self.assertTrue(all(s["actual_source"] == "pil_fallback" for s in res_fb["product"]["scene_sources"]))
            self.assertTrue(all("simulated ComfyUI OOM" in (s["fallback_reason"] or "") for s in res_fb["product"]["scene_sources"]))


class WanxiangHardwareAndCapabilityTelemetryTests(unittest.TestCase):
    def test_amd_vram_telemetry_real_and_fail_closed_unknown(self) -> None:
        from unittest.mock import patch

        snap = probe_host_resources()
        self.assertGreaterEqual(snap.logical_cpu_count or 0, 1)
        if snap.gpu_available_memory_bytes is not None:
            self.assertNotEqual(snap.gpu_memory_source, "unknown")
            self.assertGreater(snap.gpu_available_memory_bytes, 0)
            self.assertIsNotNone(snap.gpu_total_memory_bytes)
            # Ensure we are not using 32-bit WMI AdapterRAM
            self.assertNotIn("wmi", snap.gpu_memory_source.lower())

        # Fail-closed when both DXGI and Registry probes fail
        with patch("muse.resource_governor._probe_gpu_memory_dxgi", return_value=None), \
             patch("muse.resource_governor._probe_gpu_memory_registry_and_counter", return_value=None):
            unknown_snap = probe_host_resources()
            self.assertIsNone(unknown_snap.gpu_available_memory_bytes)
            self.assertEqual(unknown_snap.gpu_memory_source, "unknown")
            self.assertIsNotNone(unknown_snap.gpu_memory_reason)
            decision = ResourcePolicy().decide(unknown_snap)
            self.assertIn("gpu_memory_unverified", decision.reasons)

    def test_comfyui_capability_registration_and_stepwise_promotion(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "capabilities.sqlite3"
            with CapabilityRegistry(db) as reg:
                with patch("muse.capabilities._probe_loopback_http_json") as mock_probe:
                    mock_probe.side_effect = [
                        {"online": True, "status_code": 200, "payload": {"system": {"comfyui_version": "0.23.0"}}, "error": None},
                        {"online": True, "status_code": 200, "payload": {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["sdxl.safetensors"]]}}}}, "error": None},
                        {"online": False, "status_code": None, "payload": None, "error": "URLError: refused"},
                    ]
                    sync_res = sync_muse_builtin_capabilities(reg, tmp)
                self.assertTrue(sync_res["comfyui"]["online"])
                self.assertFalse(sync_res["lmstudio"]["online"])

                comfy = reg.get("muse.comfyui_shot_source")
                self.assertIsNotNone(comfy)
                self.assertEqual(comfy["metadata"]["contract"]["lifecycle_stage"], "registered")
                self.assertEqual(comfy["metadata"]["contract"]["health_status"], "healthy")

                # Cannot jump to production without test result
                with self.assertRaises(ValueError):
                    reg.promote_lifecycle("muse.comfyui_shot_source", "production", reason="skip test")

                # Stepwise: health_check (done) -> test -> promote runnable -> promote production
                reg.record_test_result("muse.comfyui_shot_source", passed=True, test_command="pytest", detail="comfyui+fallback ok")
                reg.promote_lifecycle("muse.comfyui_shot_source", "runnable", reason="health+test verified")
                prod = reg.promote_lifecycle("muse.comfyui_shot_source", "production", reason="e2e verified")
                self.assertEqual(prod["metadata"]["contract"]["lifecycle_stage"], "production")

                lms = reg.get("muse.lmstudio_local")
                self.assertIsNotNone(lms)
                self.assertEqual(lms["metadata"]["contract"]["health_status"], "unavailable")
                self.assertEqual(lms["metadata"]["contract"]["lifecycle_stage"], "discovered")


class WanxiangHardeningAndCoverageTests(unittest.TestCase):
    """R3 hardening & coverage gap tests (human gate, hash binding, DXGI, ComfyUI fallbacks, lifecycle, Workflow C)."""

    def _build_synthetic_product(self, ws: Path) -> tuple[Path, str, str]:
        inv = discover_media_tools()
        if not any(t.tool_id == "ffmpeg" for t in inv.tools):
            self.skipTest("ffmpeg not installed in this environment")

        def fake_synth(segments, output_path, **kwargs):
            _write_synthetic_speech_wav(Path(output_path), duration_seconds=3.6)
            return {
                "status": "completed",
                "engine": "test-synthetic-pcm",
                "model_repo": "muse/test-fixture",
                "model_revision": "0000000000000000000000000000000000000000",
                "license": "Apache-2.0",
                "segments": [
                    {"start_seconds": 0.0, "end_seconds": 1.2, "duration_seconds": 1.2},
                    {"start_seconds": 1.2, "end_seconds": 2.4, "duration_seconds": 1.2},
                    {"start_seconds": 2.4, "end_seconds": 3.6, "duration_seconds": 1.2},
                ],
            }

        res = run_one_click_video_via_commander(
            ws,
            topic="Hardening Test Video",
            platform="douyin",
            language="zh-HK",
            narration_synthesizer=fake_synth,
        )
        self.assertTrue(res["ok"], f"Pipeline failed: {res}")
        return ws / "data" / "products", res["product"]["initiative_id"], res["product"]["version_id"]

    def test_human_review_passphrase_scrypt_and_non_tty_rejection(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "security" / "human_review_passphrase.json"
            rec = hash_human_review_passphrase("my-secret-pass-2026")
            self.assertEqual(rec["algorithm"], "scrypt")
            self.assertNotIn("my-secret-pass-2026", json.dumps(rec))

            with self.assertRaises(ValueError):
                hash_human_review_passphrase("short")

            save_human_review_passphrase_hash(store, "my-secret-pass-2026")
            self.assertTrue(verify_human_review_passphrase("my-secret-pass-2026", store))
            self.assertFalse(verify_human_review_passphrase("wrong-passphrase", store))
            self.assertFalse(verify_human_review_passphrase("", store))
            self.assertFalse(verify_human_review_passphrase("my-secret-pass-2026", Path(tmp) / "missing.json"))

            # Non-TTY stdin must be rejected so agents cannot set the owner's passphrase
            with patch("sys.stdin.isatty", return_value=False):
                with self.assertRaises(PermissionError):
                    set_human_review_passphrase_interactive(store)

    def test_human_review_gate_rejects_fake_identity_missing_passphrase_and_cross_origin_csrf(self) -> None:
        import http.client
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            test_pass = "owner-passphrase-r3-2026"
            save_human_review_passphrase_hash(default_human_review_passphrase_path(products_root), test_pass)

            server, token = create_status_server(
                task_db=ws / "data" / "commander" / "tasks.sqlite3",
                progress_db=ws / "data" / "commander" / "progress.sqlite3",
                capability_db=ws / "data" / "capabilities.sqlite3",
                products_dir=products_root,
                port=0,
                enable_http_human_review_approve=True,
            )
            self.assertEqual(server.server_address[0], "127.0.0.1")
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def raw_post(path: str, body: bytes, headers: dict[str, str]) -> tuple[int, dict]:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    conn.request("POST", path, body=body, headers=headers)
                    resp = conn.getresponse()
                    data = json.loads(resp.read().decode("utf-8"))
                    return resp.status, data
                finally:
                    conn.close()

            url_path = f"/api/v1/products/{init_id}/{ver_id}/human-review/approve"
            valid_payload = json.dumps({
                "reviewer": "user:owner",
                "decision": "approved",
                "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                "passphrase": test_pass,
                "test_fixture": True,
            }).encode("utf-8")

            try:
                # 1. Fake identity (agent: and unprefixed) -> 403
                for bad_actor in ("agent:spoof", "muse-owner", ""):
                    st, _ = raw_post(
                        url_path,
                        json.dumps({
                            "reviewer": bad_actor,
                            "decision": "approved",
                            "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                            "passphrase": test_pass,
                            "test_fixture": True,
                        }).encode("utf-8"),
                        {
                            "Host": f"127.0.0.1:{port}",
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                            HUMAN_REVIEW_HEADER_NAME: "1",
                        },
                    )
                    self.assertEqual(st, 403, f"expected 403 for fake identity {bad_actor!r}")

                # 2. Missing passphrase / wrong passphrase -> 403
                for bad_pass in (None, "", "wrong-passphrase-123"):
                    payload_dict = {
                        "reviewer": "user:owner",
                        "decision": "approved",
                        "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                        "test_fixture": True,
                    }
                    if bad_pass is not None:
                        payload_dict["passphrase"] = bad_pass
                    st, _ = raw_post(
                        url_path,
                        json.dumps(payload_dict).encode("utf-8"),
                        {
                            "Host": f"127.0.0.1:{port}",
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                            HUMAN_REVIEW_HEADER_NAME: "1",
                        },
                    )
                    self.assertEqual(st, 403, f"expected 403 for bad passphrase {bad_pass!r}")

                # 3. Cross-origin request -> 403
                st, _ = raw_post(
                    url_path,
                    valid_payload,
                    {
                        "Host": f"127.0.0.1:{port}",
                        "Origin": "https://evil.example",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                )
                self.assertEqual(st, 403)

                # 4. DNS rebinding Host header -> 421
                st, _ = raw_post(
                    url_path,
                    valid_payload,
                    {
                        "Host": f"rebind.evil.example:{port}",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                )
                self.assertEqual(st, 421)

                # 5. Missing custom anti-CSRF header -> 403
                st, _ = raw_post(
                    url_path,
                    valid_payload,
                    {
                        "Host": f"127.0.0.1:{port}",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                )
                self.assertEqual(st, 403)

                # 6. Non-JSON Content-Type -> 415
                st, _ = raw_post(
                    url_path,
                    valid_payload,
                    {
                        "Host": f"127.0.0.1:{port}",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "text/plain",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                )
                self.assertEqual(st, 415)

                # 7. Valid test_fixture=True request -> 200, NOT counted as real approval
                st, data = raw_post(
                    url_path,
                    valid_payload,
                    {
                        "Host": f"127.0.0.1:{port}",
                        "Origin": f"http://127.0.0.1:{port}",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                )
                self.assertEqual(st, 200)
                self.assertTrue(data["test_fixture"])
                self.assertFalse(data["ready_to_publish"])
                self.assertFalse(data["human_review"]["real_human_approved"])
            finally:
                server.shutdown()
                server.server_close()

    def test_human_review_hash_binding_invalidates_on_video_srt_or_wav_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            test_pass = "owner-passphrase-hash-bind"
            save_human_review_passphrase_hash(default_human_review_passphrase_path(products_root), test_pass)

            submit_human_review(
                products_root, init_id, ver_id,
                reviewer="user:owner",
                decision="approved",
                confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                passphrase=test_pass,
                test_fixture=False,
            )
            self.assertTrue(verify_human_review_binding(products_root, init_id, ver_id)["valid"])
            self.assertTrue(build_products(products_root)[0]["quality_gate"]["ready_to_publish"])

            prod_dir = products_root / init_id / ver_id
            for label, target in (
                ("voiceover", prod_dir / "review_package" / "voiceover.wav"),
                ("subtitles", prod_dir / "subtitles.srt"),
                ("video", prod_dir / "video.mp4"),
            ):
                orig = target.read_bytes()
                try:
                    target.write_bytes(orig + b"\x00tamper")
                    binding = verify_human_review_binding(products_root, init_id, ver_id)
                    self.assertFalse(binding["valid"], f"{label} tamper must invalidate binding")
                    self.assertEqual(binding["reason"], "artifact_hash_mismatch")
                    self.assertIn(f"{label}:sha256_mismatch", binding["mismatches"])

                    with self.assertRaises(VideoProductError):
                        VideoProductBuilder.verify_path(products_root, init_id, ver_id)

                    rows = build_products(products_root)
                    if rows:
                        self.assertFalse(rows[0]["quality_gate"]["ready_to_publish"])
                        self.assertFalse(rows[0]["human_review"]["approved"])
                finally:
                    target.write_bytes(orig)

    @unittest.skipUnless(__import__("os").name == "nt", "DXGI and Windows Registry GPU telemetry are Windows-only")
    def test_dxgi_primary_registry_fallback_and_double_failure_telemetry(self) -> None:
        from unittest.mock import patch

        # 1. DXGI primary path
        with patch("muse.resource_governor._probe_gpu_memory_dxgi", return_value={
            "available_bytes": 11 * 1024**3,
            "total_bytes": 12 * 1024**3,
            "source": "dxgi:IDXGIAdapter3.QueryVideoMemoryInfo",
            "adapter_name": "AMD Radeon RX 6750 GRE 12GB",
            "reason": None,
        }):
            snap = probe_host_resources()
            self.assertEqual(snap.gpu_available_memory_bytes, 11 * 1024**3)
            self.assertEqual(snap.gpu_memory_source, "dxgi:IDXGIAdapter3.QueryVideoMemoryInfo")

        # 2. DXGI fails -> Registry + Counter fallback succeeds
        with patch("muse.resource_governor._probe_gpu_memory_dxgi", return_value=None), \
             patch("muse.resource_governor._probe_gpu_memory_registry_and_counter", return_value={
                 "available_bytes": 9 * 1024**3,
                 "total_bytes": 12 * 1024**3,
                 "source": "windows_registry_qwMemorySize+gpu_adapter_memory_counter",
                 "adapter_name": "AMD Radeon RX 6750 GRE 12GB",
                 "reason": None,
             }):
            snap_fb = probe_host_resources()
            self.assertEqual(snap_fb.gpu_available_memory_bytes, 9 * 1024**3)
            self.assertEqual(snap_fb.gpu_memory_source, "windows_registry_qwMemorySize+gpu_adapter_memory_counter")

        # 3. Both DXGI and Registry fail -> fail-closed unknown
        with patch("muse.resource_governor._probe_gpu_memory_dxgi", return_value=None), \
             patch("muse.resource_governor._probe_gpu_memory_registry_and_counter", return_value=None):
            snap_fail = probe_host_resources()
            self.assertIsNone(snap_fail.gpu_available_memory_bytes)
            self.assertEqual(snap_fail.gpu_memory_source, "unknown")
            self.assertIn("unavailable", snap_fail.gpu_memory_reason or "")
            self.assertIn("gpu_memory_unverified", ResourcePolicy().decide(snap_fail).reasons)

    def test_comfyui_all_fallback_reasons_and_success_path(self) -> None:
        from unittest.mock import patch

        inv = discover_media_tools()
        if not any(t.tool_id == "ffmpeg" for t in inv.tools):
            self.skipTest("ffmpeg not installed in this environment")

        def fake_synth(segments, output_path, **kwargs):
            _write_synthetic_speech_wav(Path(output_path), duration_seconds=3.0)
            return {
                "status": "completed",
                "engine": "test-synthetic-pcm",
                "model_repo": "muse/test-fixture",
                "model_revision": "0000000000000000000000000000000000000000",
                "license": "Apache-2.0",
                "segments": [
                    {"start_seconds": 0.0, "end_seconds": 1.0, "duration_seconds": 1.0},
                    {"start_seconds": 1.0, "end_seconds": 2.0, "duration_seconds": 1.0},
                    {"start_seconds": 2.0, "end_seconds": 3.0, "duration_seconds": 1.0},
                ],
            }

        with tempfile.TemporaryDirectory() as tmp:
            # Fallback 1: ComfyUI offline
            with patch("muse.one_click_video.probe_comfyui_shot_source", return_value={
                "online": False, "version": None, "checkpoints": [], "error": "URLError: connection refused",
            }):
                res_off = run_one_click_video_via_commander(
                    Path(tmp) / "offline",
                    topic="ComfyUI Offline Fallback",
                    narration_synthesizer=fake_synth,
                    shot_source="comfyui",
                )
            self.assertTrue(res_off["ok"])
            self.assertTrue(res_off["qa"]["passed"])
            self.assertTrue(all(s["actual_source"] == "pil_fallback" for s in res_off["product"]["scene_sources"]))
            self.assertTrue(all("ComfyUI offline" in (s["fallback_reason"] or "") for s in res_off["product"]["scene_sources"]))

            # Fallback 2: ComfyUI online but 0 checkpoints installed
            with patch("muse.one_click_video.probe_comfyui_shot_source", return_value={
                "online": True, "version": "0.23.0", "checkpoints": [], "error": None,
            }):
                res_nockpt = run_one_click_video_via_commander(
                    Path(tmp) / "nockpt",
                    topic="ComfyUI No Checkpoints Fallback",
                    narration_synthesizer=fake_synth,
                    shot_source="comfyui",
                )
            self.assertTrue(res_nockpt["ok"])
            self.assertTrue(res_nockpt["qa"]["passed"])
            self.assertTrue(all("no checkpoints installed" in (s["fallback_reason"] or "") for s in res_nockpt["product"]["scene_sources"]))

            # Fallback 3: Inference timeout
            def timeout_renderer(**kwargs):
                raise TimeoutError("ComfyUI prompt timed out after 60s")

            res_to = run_one_click_video_via_commander(
                Path(tmp) / "timeout",
                topic="ComfyUI Timeout Fallback",
                narration_synthesizer=fake_synth,
                shot_source="comfyui",
                comfyui_shot_renderer=timeout_renderer,
            )
            self.assertTrue(res_to["ok"])
            self.assertTrue(res_to["qa"]["passed"])
            self.assertTrue(all("timed out" in (s["fallback_reason"] or "") for s in res_to["product"]["scene_sources"]))

    def test_capability_lifecycle_rejects_failed_test_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "capabilities.sqlite3"
            with CapabilityRegistry(db) as reg:
                reg.register_standard_capability(
                    capability_id="muse.test.fail_gate",
                    domain="video",
                    name="Fail Gate Cap",
                    description="Cannot promote with failed test",
                    lifecycle_stage="registered",
                    health_status="unknown",
                )
                reg.record_health_check("muse.test.fail_gate", health_status="healthy", detail="ok")
                reg.record_test_result("muse.test.fail_gate", passed=False, test_command="pytest", detail="1 failed")
                with self.assertRaises(ValueError):
                    reg.promote_lifecycle("muse.test.fail_gate", "production", reason="must fail closed")

    def test_workflow_c_publish_rejects_unapproved_and_agent_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            res = run_workflow_c(ws, "Workflow C publish gate test")
            self.assertEqual(res["statuses"]["opportunity"], "succeeded")
            self.assertEqual(res["statuses"]["bundle"], "succeeded")
            self.assertEqual(res["statuses"]["revenue"], "succeeded")
            self.assertEqual(res["statuses"]["publish"], "waiting_approval")

            # Direct call to wf_c.publish handler without human decision must raise PermissionError
            publish_ticket = next(t for t in res["tickets"] if t["key"] == "publish")
            handlers = build_workflow_c_handlers(ws)
            with self.assertRaises(PermissionError):
                handlers["wf_c.publish"]({
                    "task_id": publish_ticket["task_id"],
                    "commander_root": str(ws / "data" / "commander"),
                    "payload": {"plan_id": res["plan_id"], "goal": "Workflow C publish gate test"},
                })

            # Agent approval attempt must be rejected
            with self.assertRaises((PermissionError, ValueError)):
                approve_publish(ws, res, approved_by="agent:auto-publisher")

            # Human approval succeeds, but publish_allowed stays False (Muse never auto-publishes)
            approved = approve_publish(ws, res, approved_by="user:muse-owner")
            self.assertEqual(approved["statuses"]["publish"], "succeeded")
            pub_state = json.loads((Path(res["run_dir"]) / "publish.json").read_text(encoding="utf-8"))
            self.assertFalse(pub_state["published_by_muse"])
            self.assertFalse(pub_state["publish_allowed"])

    def test_r4_manifest_hand_edit_rejected_by_hmac_even_with_matching_hashes(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            store = default_human_review_passphrase_path(products_root)
            owner_pass = "owner-strong-passphrase-r4-2026"
            save_human_review_passphrase_hash(store, owner_pass)
            live_fp = get_passphrase_file_fingerprint(store)

            prod_dir = products_root / init_id / ver_id
            manifest_path = prod_dir / "manifest.json"

            # 1. Hand-edit manifest.json with matching 3-file hashes + copied fingerprint + forged HMAC tag
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

            def _sha(p: Path) -> str:
                return hashlib.sha256(p.read_bytes()).hexdigest()

            manifest["human_review"] = {
                "status": "approved",
                "approved": True,
                "real_human_approved": True,
                "test_fixture": False,
                "passphrase_verified": True,
                "decision": "approved",
                "reviewer": "user:owner",
                "reviewed_at": "2026-12-06T12:00:00+00:00",
                "notes": "forged manifest edit",
                "checklist_checked": [],
                "bound_video_sha256": _sha(prod_dir / "video.mp4"),
                "bound_subtitles_sha256": _sha(prod_dir / "subtitles.srt"),
                "bound_voiceover_sha256": _sha(prod_dir / "review_package" / "voiceover.wav"),
                "passphrase_file_fingerprint": live_fp,
                "hmac_algorithm": HUMAN_REVIEW_HMAC_ALGORITHM,
                "hmac_tag": "a" * 64,
            }
            manifest["quality_gate"]["ready_to_publish"] = True
            manifest["status"] = "reviewed_ready"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

            # Publish authorization with passphrase re-verification MUST reject the forged HMAC tag
            check_forged = verify_human_review_binding(
                products_root,
                init_id,
                ver_id,
                passphrase=owner_pass,
                expected_passphrase_fingerprint=live_fp,
                require_hmac=True,
            )
            self.assertFalse(check_forged["valid"])
            self.assertEqual(check_forged["reason"], "hmac_tag_mismatch")

            # Missing passphrase when require_hmac=True must also fail closed
            check_no_pass = verify_human_review_binding(
                products_root, init_id, ver_id, require_hmac=True
            )
            self.assertFalse(check_no_pass["valid"])
            self.assertEqual(check_no_pass["reason"], "passphrase_required_for_hmac_verification")

            # 2. Legitimate approval passes full HMAC + fingerprint re-verification
            manifest["human_review"]["approved"] = False
            manifest["human_review"]["decision"] = "pending"
            manifest["human_review"]["status"] = "pending"
            manifest["quality_gate"]["ready_to_publish"] = False
            manifest["status"] = "testing"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

            outcome = submit_human_review(
                products_root,
                init_id,
                ver_id,
                reviewer="user:owner",
                decision="approved",
                notes="legit review",
                confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                passphrase=owner_pass,
                expected_passphrase_fingerprint=live_fp,
                test_fixture=False,
            )
            self.assertTrue(outcome["ready_to_publish"])
            self.assertEqual(outcome["human_review"]["hmac_algorithm"], HUMAN_REVIEW_HMAC_ALGORITHM)
            self.assertEqual(len(outcome["human_review"]["hmac_tag"]), 64)

            check_ok = verify_human_review_binding(
                products_root,
                init_id,
                ver_id,
                passphrase=owner_pass,
                expected_passphrase_fingerprint=live_fp,
                require_hmac=True,
            )
            self.assertTrue(check_ok["valid"])
            self.assertTrue(check_ok["hmac_verified"])

            # 3. Even modifying `notes` after approval breaks HMAC
            tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
            tampered["human_review"]["notes"] = "tampered note"
            manifest_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
            check_tampered = verify_human_review_binding(
                products_root, init_id, ver_id, passphrase=owner_pass, require_hmac=True
            )
            self.assertFalse(check_tampered["valid"])
            self.assertEqual(check_tampered["reason"], "hmac_tag_mismatch")

    def test_r4_passphrase_file_replacement_and_rotation_require_old_passphrase(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            store = default_human_review_passphrase_path(products_root)

            # Min length 12 enforced (11 chars rejected)
            self.assertGreaterEqual(HUMAN_REVIEW_PASSPHRASE_MIN_LEN, 12)
            with self.assertRaises(ValueError):
                hash_human_review_passphrase("12345678901")

            pass1 = "first-owner-passphrase-2026"
            pass2 = "second-owner-passphrase-2026"
            save_human_review_passphrase_hash(store, pass1)
            rec = json.loads(store.read_text(encoding="utf-8"))
            self.assertGreaterEqual(rec["n"], 131072)
            self.assertEqual(rec["n"], HUMAN_REVIEW_SCRYPT_N)
            fp1 = get_passphrase_file_fingerprint(store)

            # Changing passphrase without old_passphrase or with wrong old_passphrase MUST fail
            with self.assertRaises(PermissionError):
                save_human_review_passphrase_hash(store, pass2)
            with self.assertRaises(PermissionError):
                save_human_review_passphrase_hash(store, pass2, old_passphrase="wrong-old-passphrase")

            # Approve product with pass1
            submit_human_review(
                products_root,
                init_id,
                ver_id,
                reviewer="user:owner",
                decision="approved",
                confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                passphrase=pass1,
                expected_passphrase_fingerprint=fp1,
                test_fixture=False,
            )

            # Rotate passphrase legitimately with old_passphrase -> fingerprint changes
            save_human_review_passphrase_hash(store, pass2, old_passphrase=pass1)
            fp2 = get_passphrase_file_fingerprint(store)
            self.assertNotEqual(fp1, fp2)

            # Old approval is now fail-closed invalidated due to passphrase file fingerprint change
            binding = verify_human_review_binding(products_root, init_id, ver_id, passphrase=pass2, require_hmac=True)
            self.assertFalse(binding["valid"])
            self.assertEqual(binding["reason"], "passphrase_fingerprint_mismatch")

            with self.assertRaises(VideoProductError):
                VideoProductBuilder.verify_path(products_root, init_id, ver_id)

            # Submitting new approval with stale expected_passphrase_fingerprint is rejected
            with self.assertRaises(PermissionError):
                submit_human_review(
                    products_root,
                    init_id,
                    ver_id,
                    reviewer="user:owner",
                    decision="approved",
                    confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                    passphrase=pass2,
                    expected_passphrase_fingerprint=fp1,
                    test_fixture=False,
                )

    def test_r4_interactive_cli_non_tty_rejection_and_tty_happy_path(self) -> None:
        import io
        from contextlib import redirect_stdout
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            store = default_human_review_passphrase_path(products_root)
            owner_pass = "tty-owner-passphrase-2026"
            save_human_review_passphrase_hash(store, owner_pass)
            fp = get_passphrase_file_fingerprint(store)

            # Non-TTY must reject set, approve, and verify-publish-auth
            with patch("sys.stdin.isatty", return_value=False):
                with self.assertRaises(PermissionError):
                    set_human_review_passphrase_interactive(store)
                with self.assertRaises(PermissionError):
                    approve_human_review_interactive(products_root, init_id, ver_id, reviewer="user:owner")
                with self.assertRaises(PermissionError):
                    verify_publish_authorization_interactive(products_root, init_id, ver_id)

            # Simulated TTY interactive approve displays 3 hashes + checklist + fingerprint and writes HMAC
            buf = io.StringIO()
            with patch("sys.stdin.isatty", return_value=True), \
                 patch("builtins.input", side_effect=[HUMAN_REVIEW_CONFIRMATION_PHRASE, "TTY approved"]), \
                 patch("getpass.getpass", return_value=owner_pass), \
                 redirect_stdout(buf):
                outcome = approve_human_review_interactive(
                    products_root,
                    init_id,
                    ver_id,
                    reviewer="user:owner",
                    expected_passphrase_fingerprint=fp,
                )
            out_text = buf.getvalue()
            self.assertIn("video.mp4", out_text)
            self.assertIn("subtitles.srt", out_text)
            self.assertIn("voiceover.wav", out_text)
            self.assertIn("visual_composition_and_aesthetics", out_text)
            self.assertIn(fp, out_text)
            self.assertTrue(outcome["ready_to_publish"])

            # Simulated TTY interactive verify-publish-auth re-verifies passphrase + HMAC
            with patch("sys.stdin.isatty", return_value=True), \
                 patch("getpass.getpass", return_value=owner_pass):
                res = verify_publish_authorization_interactive(
                    products_root, init_id, ver_id, expected_passphrase_fingerprint=fp
                )
            self.assertTrue(res["valid"])
            self.assertTrue(res["hmac_verified"])

    def test_r4_http_approve_endpoint_disabled_by_default_and_dashboard_cli_hint(self) -> None:
        import http.client
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            products_root, init_id, ver_id = self._build_synthetic_product(ws)
            owner_pass = "http-default-off-pass-2026"
            save_human_review_passphrase_hash(default_human_review_passphrase_path(products_root), owner_pass)

            # Default server: enable_http_human_review_approve is False
            server, token = create_status_server(
                task_db=ws / "data" / "commander" / "tasks.sqlite3",
                progress_db=ws / "data" / "commander" / "progress.sqlite3",
                capability_db=ws / "data" / "capabilities.sqlite3",
                products_dir=products_root,
                port=0,
            )
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request(
                    "POST",
                    f"/api/v1/products/{init_id}/{ver_id}/human-review/approve",
                    body=json.dumps({
                        "reviewer": "user:owner",
                        "decision": "approved",
                        "confirmation": HUMAN_REVIEW_CONFIRMATION_PHRASE,
                        "passphrase": owner_pass,
                        "test_fixture": False,
                    }).encode("utf-8"),
                    headers={
                        "Host": f"127.0.0.1:{port}",
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        HUMAN_REVIEW_HEADER_NAME: "1",
                    },
                )
                resp = conn.getresponse()
                body = json.loads(resp.read().decode("utf-8"))
                conn.close()
                self.assertEqual(resp.status, 403)
                self.assertIn("disabled by default", body["error"])
                self.assertIn("approve-review", body["cli_command"])

                # Read-only GET /api/v1/products/.../human-review returns status + CLI command hint
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request(
                    "GET",
                    f"/api/v1/products/{init_id}/{ver_id}/human-review",
                    headers={"Host": f"127.0.0.1:{port}", "Authorization": f"Bearer {token}"},
                )
                resp2 = conn.getresponse()
                body2 = json.loads(resp2.read().decode("utf-8"))
                conn.close()
                self.assertEqual(resp2.status, 200)
                self.assertFalse(body2["human_review"]["http_approve_enabled"])
                self.assertTrue(body2["human_review"]["publish_requires_passphrase_reverify"])
                self.assertIn("approve-review", body2["human_review"]["cli_approve_command"])
                self.assertIn("verify-publish-auth", body2["human_review"]["cli_verify_command"])

                # Read-only build_products also exposes CLI hint
                rows = build_products(products_root)
                self.assertEqual(len(rows), 1)
                self.assertFalse(rows[0]["human_review"]["http_approve_enabled"])
                self.assertIn("approve-review", rows[0]["human_review"]["cli_approve_command"])
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
