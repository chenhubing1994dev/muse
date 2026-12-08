"""End-to-end verification tests for Muse Commercial Monetization (Checkpoint 022)."""
from __future__ import annotations

import contextlib
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from unittest import mock

from muse.commercial_workflows import (
    WORKFLOW_CANTONESE_VIDEO,
    WORKFLOW_DIGITAL_PRODUCT,
    export_commercial_run,
    generate_operator_handoff,
    inspect_run_revenue,
    inspect_workflow,
    issue_delivery_receipt,
    list_workflows,
    load_run_manifest,
    reconcile_verified_settlement,
    record_platform_publish_receipt,
    review_commercial_run,
    run_commercial_workflow,
)
from muse.omega_api import handle_omega


@contextlib.contextmanager
def _ensure_tts_for_ci():
    repo = Path(__file__).resolve().parents[1]
    pkg = repo / ".muse-canto-tts-py314"
    mdl = repo / "data" / "models" / "canto-tts-nano"
    from muse.cantonese_tts import preflight_cantonese_tts_runtime

    if pkg.is_dir() and mdl.is_dir() and preflight_cantonese_tts_runtime(pkg, mdl).get("status") == "ready":
        yield
        return

    def _fake_synth(segments, out_wav, **_kw):
        sr = 24000
        dur_each = 1.5
        frames = bytearray()
        timed = []
        cursor = 0.0
        for idx, _seg in enumerate(segments):
            n = int(sr * dur_each)
            freq = 320.0 + idx * 35.0
            for i in range(n):
                val = int(9000 * math.sin(2 * math.pi * freq * i / sr))
                frames.extend(struct.pack("<h", val))
            timed.append({"start_seconds": cursor, "end_seconds": cursor + dur_each, "duration_seconds": dur_each})
            cursor += dur_each
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(bytes(frames))
        return {"segments": timed}

    with (
        mock.patch("muse.one_click_video.preflight_cantonese_tts_runtime", return_value={"status": "ready", "model_loaded": True}),
        mock.patch("muse.one_click_video.synthesize_cantonese_segment_payload_with_runtime", side_effect=_fake_synth),
    ):
        yield


class TestCheckpoint022CommercialWorkflows(unittest.TestCase):
    def _cli_env(self) -> dict[str, str]:
        env = dict(os.environ)
        repo_src = str(Path(__file__).resolve().parents[1] / "src")
        env["PYTHONPATH"] = repo_src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env["NO_PROXY"] = "127.0.0.1,localhost,::1"
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def test_cli_list_and_inspect_both_workflows(self) -> None:
        wfs = list_workflows()
        ids = {w["workflow_id"] for w in wfs}
        self.assertIn(WORKFLOW_CANTONESE_VIDEO, ids)
        self.assertIn(WORKFLOW_DIGITAL_PRODUCT, ids)

        p_list = subprocess.run(
            [sys.executable, "-m", "muse.cli", "business", "list"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self._cli_env(),
            timeout=30,
        )
        self.assertEqual(p_list.returncode, 0, p_list.stderr)
        data = json.loads(p_list.stdout)
        self.assertEqual(len(data["workflows"]), 2)

        p_ins = subprocess.run(
            [sys.executable, "-m", "muse.cli", "business", "inspect", WORKFLOW_CANTONESE_VIDEO],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self._cli_env(),
            timeout=30,
        )
        self.assertEqual(p_ins.returncode, 0, p_ins.stderr)
        ins = json.loads(p_ins.stdout)
        self.assertEqual(ins["publish_mode"], "draft_only")
        self.assertTrue(ins["requires_human_decision"])

    def test_workflow_a_cantonese_video_full_e2e_and_gates(self) -> None:
        with _ensure_tts_for_ci(), tempfile.TemporaryDirectory(prefix="muse_ckpt022_vid_") as tmp:
            ws = Path(tmp)
            brief = {
                "topic": "本地 AI 粤语短视频流水线实测：零云端依赖出片",
                "target_audience": "独立开发者与粤语科技创作者",
                "language": "zh-HK",
                "duration_seconds": 35,
                "platforms": ["douyin", "bilibili", "xiaohongshu", "youtube_shorts"],
                "content_goal": "验证真实本地出片、人工复核与四平台草稿包导出",
            }
            manifest = run_commercial_workflow(
                ws,
                WORKFLOW_CANTONESE_VIDEO,
                brief,
                operator="user:test-creator",
                shot_source="pil",
            )
            run_id = manifest["run_id"]
            self.assertEqual(manifest["status"], "awaiting_human_review")
            self.assertTrue(manifest["commander"]["receipt_chain_ok"])
            self.assertFalse(manifest["stages"]["video_production"]["provenance"]["wan_used"])
            self.assertEqual(
                manifest["stages"]["video_production"]["provenance"]["provenance_category"],
                "DETERMINISTIC_RENDER",
            )
            self.assertTrue(manifest["qa_report"]["passed"])

            # Fail-closed: export before human.decision approval must fail
            with self.assertRaises(PermissionError):
                export_commercial_run(ws, run_id)

            # Fail-closed: non-human actor cannot approve
            with self.assertRaises(PermissionError):
                review_commercial_run(
                    ws,
                    run_id,
                    decision="approved",
                    actor="agent:autobot",
                    confirmation="APPROVE",
                )

            # Real human.decision approval
            reviewed = review_commercial_run(
                ws,
                run_id,
                decision="approved",
                actor="user:test-creator",
                confirmation="APPROVE",
                notes="Visual, Cantonese narration, subtitles, cover and copy checked.",
            )
            self.assertTrue(reviewed["human_review"]["approved"])
            self.assertIsNotNone(reviewed["human_review"]["decision_event_id"])

            # Export 4-platform draft_only pack
            exported = export_commercial_run(ws, run_id, data_origin="test")
            exp = exported["export_package"]
            self.assertEqual(exp["publish_mode"], "draft_only")
            self.assertFalse(exp["external_publish_executed"])
            self.assertEqual(set(exp["platform_drafts"].keys()), {"douyin", "bilibili", "xiaohongshu", "youtube_shorts"})
            for plat, pd in exp["platform_drafts"].items():
                self.assertEqual(pd["publish_status"], "draft_only", plat)
                self.assertFalse(pd["can_publish"], plat)

            zip_path = ws / exp["zip_artifact"]["relative_path"]
            self.assertTrue(zip_path.is_file())
            with zipfile.ZipFile(zip_path, "r") as zf:
                self.assertIsNone(zf.testzip())
                names = set(zf.namelist())
                for req in (
                    "final.mp4",
                    "cover.png",
                    "subtitles.srt",
                    "voiceover_script.txt",
                    "fact_check.json",
                    "qa_report.json",
                    "UPLOAD_GUIDE.md",
                    "package_manifest.json",
                    "SHA256SUMS.txt",
                    "platforms/douyin_draft.json",
                    "platforms/bilibili_draft.json",
                    "platforms/xiaohongshu_draft.json",
                    "platforms/youtube_shorts_draft.json",
                ):
                    self.assertIn(req, names)
                xhs = json.loads(zf.read("platforms/xiaohongshu_draft.json").decode("utf-8"))
                self.assertLessEqual(len(xhs["selected_title"]), 20)

            # Delivery receipt & RevenueLedger (strictly US$0.00 settled revenue)
            delivered = issue_delivery_receipt(ws, run_id, delivered_to="local_review_desk")
            rcpt = delivered["delivery_receipt"]
            self.assertFalse(rcpt["external_publish_executed"])
            self.assertFalse(rcpt["payment_settled"])
            self.assertEqual(rcpt["settled_revenue_display"], "US$0.00")

            rev = inspect_run_revenue(ws, run_id, currency="USD", record_cost_minor=120, cost_kind="compute_cost")
            self.assertEqual(rev["settled_revenue_display"], "US$0.00")
            self.assertEqual(rev["revenue_ledger"]["verified_settlements"], 0)
            self.assertEqual(rev["revenue_ledger"]["measured_compute_and_tool_costs_minor"], 120)
            self.assertTrue(rev["revenue_ledger"]["chain_intact"])

    def test_workflow_b_digital_product_full_e2e_and_omega_api(self) -> None:
        with tempfile.TemporaryDirectory(prefix="muse_ckpt022_dig_") as tmp:
            ws = Path(tmp)
            brief = {
                "title": "Muse 本地 AI 自动化工作流模板套件",
                "product_type": "automation_workflow_template",
                "version": "1.0.0",
                "target_users": "独立开发者与内容创作者",
                "pricing_hypothesis": {"price_hypothesis": "29", "currency": "USD"},
            }
            manifest = run_commercial_workflow(
                ws,
                WORKFLOW_DIGITAL_PRODUCT,
                brief,
                operator="user:test-creator",
            )
            run_id = manifest["run_id"]
            self.assertTrue(manifest["qa_report"]["passed"])
            self.assertTrue(manifest["qa_report"]["checks"]["example_script_executed_ok"])
            self.assertEqual(manifest["qa_report"]["example_execution"]["exit_code"], 0)

            review_commercial_run(
                ws,
                run_id,
                decision="approved",
                actor="user:test-creator",
                confirmation="APPROVE",
            )
            exported = export_commercial_run(ws, run_id)
            zip_path = ws / exported["export_package"]["zip_artifact"]["relative_path"]
            with zipfile.ZipFile(zip_path, "r") as zf:
                self.assertIsNone(zf.testzip())
                names = set(zf.namelist())
                for req in (
                    "README.md",
                    "GUIDE.md",
                    "QUICKSTART.md",
                    "CHANGELOG.md",
                    "LICENSE.txt",
                    "templates/unit_economics_template.json",
                    "examples/validate_brief_and_simulate.py",
                    "qa_report.json",
                    "package_manifest.json",
                    "SHA256SUMS.txt",
                ):
                    self.assertIn(req, names)

            delivered = issue_delivery_receipt(ws, run_id)
            self.assertEqual(delivered["status"], "delivered_local_verified")
            rev = inspect_run_revenue(ws, run_id, currency="USD")
            self.assertEqual(rev["settled_revenue_display"], "US$0.00")

            # Verify Omega API exposes commercial_workflows cleanly
            status_code, payload = handle_omega("GET", "/api/v1/omega/commerce/summary", "", b"", ws)
            self.assertEqual(status_code, 200)
            cw = payload["commerce"]["commercial_workflows"]
            self.assertEqual(cw["workflow_count"], 2)
            self.assertEqual(cw["run_count"], 1)
            self.assertEqual(cw["runs"][0]["run_id"], run_id)
            self.assertEqual(cw["runs"][0]["settled_revenue_display"], "US$0.00")

            # Tamper detection: mutating review_binding_sha256 must block re-export
            m_latest = load_run_manifest(ws, run_id)
            m_latest["review_binding_sha256"] = "0" * 64
            (ws / "data" / "commerce" / "workflow_runs" / run_id / "run_manifest.json").write_text(
                json.dumps(m_latest), encoding="utf-8"
            )
            with self.assertRaises(PermissionError):
                export_commercial_run(ws, run_id)

    def test_operator_handoff_publish_receipt_and_verified_settlement_reconciliation(self) -> None:
        import hashlib
        from muse.revenue_ledger import LedgerError

        with tempfile.TemporaryDirectory(prefix="muse_ckpt027_handoff_") as tmp:
            ws = Path(tmp)
            brief = {
                "product_name": "Muse 商业运营交接与对账套件",
                "target_audience": "独立创作者与自动化团队",
                "price_hypothesis": 29.0,
                "problem_statement": "人工发布与真实收款对账缺少防伪核验链",
                "deliverable_format": "markdown_templates_scripts_zip",
            }
            manifest = run_commercial_workflow(
                ws, WORKFLOW_DIGITAL_PRODUCT, brief, operator="user:test-creator"
            )
            run_id = manifest["run_id"]

            # Handoff before export must fail closed
            with self.assertRaises(RuntimeError):
                generate_operator_handoff(ws, run_id)

            review_commercial_run(
                ws, run_id, decision="approved", actor="user:owner", confirmation="APPROVE"
            )
            export_commercial_run(ws, run_id)

            handoff = generate_operator_handoff(ws, run_id)
            self.assertEqual(handoff["publish_mode"], "draft_only")
            self.assertTrue((ws / handoff["markdown_artifact"]["relative_path"]).is_file())
            self.assertTrue((ws / handoff["json_artifact"]["relative_path"]).is_file())

            # Publish receipt rejects non-human actor, non-https, and mismatched domain
            with self.assertRaises(PermissionError):
                record_platform_publish_receipt(
                    ws, run_id, platform="bilibili",
                    external_url="https://www.bilibili.com/video/BV1xx411c7mD",
                    external_id="BV1xx411c7mD", actor="agent:bot",
                )
            with self.assertRaises(ValueError):
                record_platform_publish_receipt(
                    ws, run_id, platform="bilibili",
                    external_url="https://example.com/fake-post",
                    external_id="fake-1", actor="user:owner",
                )

            pub = record_platform_publish_receipt(
                ws, run_id, platform="bilibili",
                external_url="https://www.bilibili.com/video/BV1xx411c7mD",
                external_id="BV1xx411c7mD", actor="user:owner", notes="manual upload verified",
            )
            self.assertFalse(pub["counts_as_revenue"])
            # Publish receipt must NEVER inflate settled revenue
            rev_before = inspect_run_revenue(ws, run_id, currency="USD")
            self.assertEqual(rev_before["settled_revenue_display"], "US$0.00")

            # Settlement reconciliation fails closed on mismatched SHA-256
            stmt = ws / "stripe_statement_2026_12.csv"
            stmt.write_text("order_id,amount_minor,currency\nord_1001,2900,USD\n", encoding="utf-8")
            real_sha = hashlib.sha256(stmt.read_bytes()).hexdigest()
            with self.assertRaises(LedgerError):
                reconcile_verified_settlement(
                    ws, run_id, provider="stripe", external_id="ord_1001",
                    amount_minor=2900, currency="USD",
                    statement_path=stmt, statement_sha256="0" * 64, actor="user:owner",
                )

            # Matching SHA-256 succeeds via verify_provider_statement()
            reconciled = reconcile_verified_settlement(
                ws, run_id, provider="stripe", external_id="ord_1001",
                amount_minor=2900, currency="USD",
                statement_path=stmt, statement_sha256=real_sha, actor="user:owner",
            )
            self.assertEqual(reconciled["revenue_ledger"]["settled_revenue_display"], "US$29.00")
            self.assertEqual(reconciled["revenue_ledger"]["verified_settlements"], 1)
            self.assertTrue(reconciled["revenue_ledger"]["chain_intact"])

            # Omega summary reflects handoff_ready, publish_receipts_count, verified_settlements_count
            code, payload = handle_omega("GET", "/api/v1/omega/commerce/summary", "", b"", ws)
            self.assertEqual(code, 200)
            r0 = payload["commerce"]["commercial_workflows"]["runs"][0]
            self.assertTrue(r0["handoff_ready"])
            self.assertEqual(r0["publish_receipts_count"], 1)
            self.assertEqual(r0["verified_settlements_count"], 1)


if __name__ == "__main__":
    unittest.main()
