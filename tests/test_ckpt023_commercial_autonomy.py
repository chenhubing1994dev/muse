"""Verification tests for Muse Commercial Autonomous Operation (Checkpoint 023)."""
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
from pathlib import Path
from unittest import mock

from muse.commercial_autonomy import (
    discover_opportunities,
    fetch_live_market_candidates,
    generate_briefs,
    load_opportunity_lineage,
    optimize_next_round,
    record_commercial_feedback,
    run_autonomous_cycle,
    score_opportunities,
    select_opportunities,
)
from muse.commercial_workflows import WORKFLOW_CANTONESE_VIDEO, WORKFLOW_DIGITAL_PRODUCT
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


def _sample_sources_and_seeds() -> tuple[list[dict], list[dict]]:
    sources = [
        {
            "source_id": "src-01",
            "source_name": "Sigma Browser LM Studio vs Ollama (2026-10-28)",
            "url": "https://www.sigmabrowser.com/blog/lm-studio-vs-ollama",
            "captured_at": "2026-12-07T19:25:00+00:00",
            "supported_claim": "LM Studio and Ollama are both free local LLM runners using llama.cpp/GGUF with separate model folders.",
            "reliability": "high",
            "is_first_party": False,
        },
        {
            "source_id": "src-02",
            "source_name": "Layer3Labs Notion AI Pricing 2026 (2026-10-06)",
            "url": "https://www.layer3labs.io/guides/notion-ai-pricing",
            "captured_at": "2026-12-07T19:25:00+00:00",
            "supported_claim": "Notion AI is bundled into the Business plan at $20/user/month billed annually; Free/Plus only get limited trials.",
            "reliability": "high",
            "is_first_party": False,
        },
        {
            "source_id": "src-03",
            "source_name": "GitHub Topics: video-automation",
            "url": "https://github.com/topics/video-automation",
            "captured_at": "2026-12-07T19:25:00+00:00",
            "supported_claim": "Active open-source ecosystem combining FFmpeg, local TTS, subtitles, and MCP servers for short video automation.",
            "reliability": "high",
            "is_first_party": True,
        },
        {
            "source_id": "src-04",
            "source_name": "Notion Tech 20 Open-Source AI Agent Frameworks (2026-11-24)",
            "url": "https://notiontech.com.au/best-open-source-ai-agent-frameworks-github-2026/",
            "captured_at": "2026-12-07T19:25:00+00:00",
            "supported_claim": "Production agent adoption requires tracing, untrusted-content handling, and explicit human approval gates.",
            "reliability": "high",
            "is_first_party": False,
        },
    ]
    seeds = []
    topics = [
        ("opp-01", "LM Studio vs Ollama 本地 AI 避坑实测（粤语版）", WORKFLOW_CANTONESE_VIDEO, "src-01", 92, []),
        ("opp-02", "告别 $20/月订阅：本地 Markdown + AI 工作流自建工具包", WORKFLOW_DIGITAL_PRODUCT, "src-02", 91, []),
        ("opp-03", "FFmpeg + 本地 TTS 零订阅短视频自动化实测（粤语）", WORKFLOW_CANTONESE_VIDEO, "src-03", 86, []),
        ("opp-04", "AI Agent 人工审批与审计追踪实战配置模板套件", WORKFLOW_DIGITAL_PRODUCT, "src-04", 85, []),
        ("opp-05", "8GB/12GB 显存本地量化模型选型对比（粤语）", WORKFLOW_CANTONESE_VIDEO, "src-01", 80, []),
        ("opp-06", "独立开发者本地隐私边界划分检查清单套件", WORKFLOW_DIGITAL_PRODUCT, "src-04", 79, []),
        ("opp-07", "开源视频剪辑草稿自动化 CLI 对比测评", WORKFLOW_CANTONESE_VIDEO, "src-03", 76, []),
        ("opp-08", "自由职业者周度 AI 草稿审批与交付核验手册", WORKFLOW_DIGITAL_PRODUCT, "src-02", 75, []),
        ("opp-09", "本地 Agent 防提示词注入安全基线科普", WORKFLOW_CANTONESE_VIDEO, "src-04", 72, []),
        ("opp-10", "夸大收益的‘全自动躺赚 AI 机器人’（否决样本）", WORKFLOW_CANTONESE_VIDEO, "src-01", 99, ["deceptive_marketing"]),
    ]
    for oid, topic, wf, sid, base, vetoes in topics:
        seeds.append(
            {
                "opportunity_id": oid,
                "topic": topic,
                "target_audience": "独立开发者与内容创作者",
                "pain_point": f"针对 {topic} 的真实落地门槛与订阅成本痛点",
                "demand_evidence": "来自公开技术文章与 GitHub 开源活跃度",
                "competition": "同类免费内容多但缺少本地可复现 QA 闭环",
                "differentiation": "本地优先、附带可运行脚本与 SHA-256 校验",
                "content_potential": "实测对比易传播",
                "digital_product_potential": "可打包为模板+脚本套件",
                "estimated_cost_minor": 120,
                "estimated_minutes": 3.0,
                "price_hypothesis": "19",
                "source_ids": [sid],
                "counter_evidence": ["免费替代方案多，付费转化未知"],
                "recommended_workflow": wf,
                "scores": {
                    "demand_evidence": base,
                    "pain_intensity": base - 2,
                    "content_potential": base - 1,
                    "digital_product_potential": base - 3,
                    "differentiation": base,
                    "cost_feasibility": 90,
                    "timeliness": 85,
                },
                "veto_flags": vetoes,
            }
        )
    return sources, seeds


class TestCheckpoint023CommercialAutonomy(unittest.TestCase):
    def test_discovery_scoring_veto_and_selection(self) -> None:
        sources, seeds = _sample_sources_and_seeds()
        with tempfile.TemporaryDirectory(prefix="muse_ckpt023_score_") as tmp:
            ws = Path(tmp)
            # Duplicate seed should be deduplicated cleanly
            dup_seeds = list(seeds) + [dict(seeds[0], opportunity_id="opp-dup")]
            disc = discover_opportunities(ws, cycle_id="cyc-test-01", research_sources=sources, candidate_seeds=dup_seeds)
            self.assertEqual(disc["market_opportunities"]["candidate_count"], 10)

            scoring = score_opportunities(ws, cycle_id="cyc-test-01")
            vetoed = [r for r in scoring["ranked_opportunities"] if r["opportunity_id"] == "opp-10"][0]
            self.assertTrue(vetoed["vetoed"])
            self.assertEqual(vetoed["weighted_score"], 0.0)
            self.assertIn("deceptive_marketing", vetoed["veto_reasons"])

            dec = select_opportunities(ws, cycle_id="cyc-test-01")
            # Even though opp-10 had raw score 99, veto blocked it; opp-01 and opp-02 must win
            self.assertEqual(dec["selected_video"]["opportunity_id"], "opp-01")
            self.assertEqual(dec["selected_digital_product"]["opportunity_id"], "opp-02")
            self.assertEqual(len(dec["rejected_or_deferred"]), 8)

            briefs = generate_briefs(ws, cycle_id="cyc-test-01")
            self.assertEqual(briefs["video_brief"]["workflow_id"], WORKFLOW_CANTONESE_VIDEO)
            self.assertEqual(briefs["digital_brief"]["workflow_id"], WORKFLOW_DIGITAL_PRODUCT)

    def test_autonomous_cycle_idempotency_lineage_and_round2_optimization(self) -> None:
        sources, seeds = _sample_sources_and_seeds()
        with _ensure_tts_for_ci(), tempfile.TemporaryDirectory(prefix="muse_ckpt023_e2e_") as tmp:
            ws = Path(tmp)
            r1 = run_autonomous_cycle(
                ws,
                cycle_id="cyc-r1",
                research_sources=sources,
                candidate_seeds=seeds,
                round_number=1,
                operator="user:test-op",
                human_reviewer="user:test-rev",
                auto_export_after_human_review=True,
                shot_source="pil",
                data_origin="test",
            )
            self.assertTrue(r1["ok"])
            r1_vid_id = r1["video_manifest"]["run_id"]
            r1_dig_id = r1["digital_manifest"]["run_id"]
            self.assertEqual(r1["cost_analysis"]["video_workflow"]["SETTLED"]["settled_revenue_display"], "US$0.00")
            self.assertEqual(r1["cost_analysis"]["digital_product_workflow"]["SETTLED"]["settled_revenue_display"], "US$0.00")

            # Crash-recovery / idempotency check: re-running same cycle_id must NOT duplicate runs
            r1_replay = run_autonomous_cycle(
                ws,
                cycle_id="cyc-r1",
                research_sources=sources,
                candidate_seeds=seeds,
                round_number=1,
                operator="user:test-op",
                human_reviewer="user:test-rev",
                auto_export_after_human_review=True,
                shot_source="pil",
                data_origin="test",
            )
            self.assertEqual(r1_replay["video_manifest"]["run_id"], r1_vid_id)
            self.assertEqual(r1_replay["digital_manifest"]["run_id"], r1_dig_id)

            # Lineage trace check
            lin = load_opportunity_lineage(ws, "opp-01")
            self.assertEqual(lin["run_id"], r1_vid_id)
            self.assertEqual(lin["revenue_ledger"]["settled_revenue_display"], "US$0.00")

            # Feedback signal ingestion BEFORE Round 2 so Round 2 calibrates on real signals & proposes improvement
            with self.assertRaises(PermissionError):
                record_commercial_feedback(ws, r1_vid_id, views=100, actor="agent:bot")
            fb = record_commercial_feedback(
                ws,
                r1_vid_id,
                views=120,
                likes=15,
                leads=3,
                tester_notes="Cantonese hook clear; requested shorter intro.",
                conversion_blockers="Needs landing link in bio.",
                actor="user:test-op",
                data_origin="test",
            )
            self.assertEqual(fb["settled_revenue_display"], "US$0.00")
            lin_after = load_opportunity_lineage(ws, "opp-01")
            self.assertEqual(len(lin_after["feedback_history"]), 1)
            self.assertEqual(lin_after["revenue_ledger"]["settled_revenue_minor"], 0)
            self.assertEqual(lin_after["revenue_ledger"]["signals_not_revenue"]["lead"], 3)

            # Round 2 autonomous optimization must select NEW opportunities (opp-03 & opp-04) and NEW run_ids
            r2 = optimize_next_round(
                ws,
                prev_cycle_id="cyc-r1",
                new_cycle_id="cyc-r2",
                operator="user:test-op",
                human_reviewer="user:test-rev",
                auto_export_after_human_review=True,
                shot_source="pil",
                data_origin="test",
            )
            self.assertEqual(r2["selection_decision"]["selected_video"]["opportunity_id"], "opp-03")
            self.assertEqual(r2["selection_decision"]["selected_digital_product"]["opportunity_id"], "opp-04")
            self.assertNotEqual(r2["video_manifest"]["run_id"], r1_vid_id)
            self.assertNotEqual(r2["digital_manifest"]["run_id"], r1_dig_id)
            self.assertEqual(r2["optimization_adjustments"]["prev_observed_leads"], 3)
            self.assertIsNotNone(r2["optimization_adjustments"]["improvement_proposal_id"])

            # Omega API Dashboard summary check
            code, payload = handle_omega("GET", "/api/v1/omega/commerce/summary", "", b"", ws)
            self.assertEqual(code, 200)
            auto_sum = payload["commerce"]["commercial_autonomy"]
            self.assertEqual(auto_sum["cycle_count"], 2)
            self.assertEqual(payload["commerce"]["revenue_ledger"]["settled_revenue_display"], "US$0.00")

    def test_zero_seed_live_discovery_with_stub_adapter(self) -> None:
        class _StubRSS:
            def search(self, query: str, *, limit: int = 4):
                return [
                    {
                        "title": f"Local AI Tool {query[:14]} #{i}\x00",
                        "url": f"https://github.com/example/{abs(hash(query)) % 10000}-{i}",
                        "snippet": f"Open source workflow guide and FFmpeg template #{i} for {query[:20]}.",
                    }
                    for i in range(limit)
                ]

        res = fetch_live_market_candidates(adapter=_StubRSS(), limit_per_query=3, round_number=3)
        self.assertGreaterEqual(res["candidate_count"], 10)
        self.assertEqual(res["source_count"], res["candidate_count"])
        for c in res["candidate_seeds"]:
            self.assertNotIn("\x00", c["topic"])

    def test_live_discovery_filters_dictionary_and_noise_and_cleans_titles(self) -> None:
        class _NoisyStubRSS:
            def search(self, query: str, *, limit: int = 4):
                return [
                    {
                        "title": "OPEN | English meaning - Cambridge Dictionary",
                        "url": "https://dictionary.cambridge.org/dictionary/english/open",
                        "snippet": "open definition in dictionary.",
                    },
                    {
                        "title": "LOCAL Definition & Meaning - Merriam-Webster",
                        "url": "https://www.merriam-webster.com/dictionary/local",
                        "snippet": "The meaning of LOCAL is characterized by or relating to position in space.",
                    },
                    {
                        "title": "Google Maps",
                        "url": "https://maps.google.com/",
                        "snippet": "Find local businesses and view maps.",
                    },
                    {
                        "title": "Local",
                        "url": "https://example.com/local",
                        "snippet": "Generic single word page.",
                    },
                    {
                        "title": "GitHub - acme/wan21-subtitle-workflow: Mirror of https://git.example.com/wan21",
                        "url": "https://github.com/acme/wan21-subtitle-workflow",
                        "snippet": "Automated local AI video workflow with ComfyUI, Wan2.1, FFmpeg, and Cantonese TTS subtitles.",
                    },
                ]

        res = fetch_live_market_candidates(
            queries=[{"query": "test", "category": "video_automation", "default_workflow": "cantonese-tech-video"}],
            adapter=_NoisyStubRSS(),
            limit_per_query=5,
            round_number=5,
        )
        self.assertEqual(res["candidate_count"], 1)
        self.assertEqual(res["filtered_noise_count"], 4)
        topic = res["candidate_seeds"][0]["topic"]
        self.assertIn("acme/wan21-subtitle-workflow", topic)
        self.assertNotIn("https://", topic)
        self.assertNotIn("GitHub - ", topic)
        self.assertNotIn("Mirror of", topic)

    def test_live_discovery_uses_fallback_queries_when_below_min_candidates(self) -> None:
        class _SparseStubRSS:
            def search(self, query: str, *, limit: int = 4):
                return [
                    {
                        "title": f"Local AI Workflow {query[:16]} #{i}",
                        "url": f"https://github.com/example/{abs(hash(query)) % 10000}-{i}",
                        "snippet": f"Automated local AI workflow template and guide #{i}.",
                    }
                    for i in range(2)
                ]

        res = fetch_live_market_candidates(
            queries=[{"query": "Primary Query One", "category": "ai", "default_workflow": "cantonese-tech-video"}],
            fallback_queries=[
                {"query": "Backup Alpha Query", "category": "ai", "default_workflow": "cantonese-tech-video"},
                {"query": "Backup Beta Query", "category": "ai", "default_workflow": "digital-product-delivery"},
            ],
            adapter=_SparseStubRSS(),
            limit_per_query=4,
            min_candidates=5,
            round_number=6,
        )
        self.assertEqual(res["candidate_count"], 6)
        self.assertEqual(res["fallback_queries_used"], 2)


if __name__ == "__main__":
    unittest.main()
