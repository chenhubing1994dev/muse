"""Isolated local end-to-end commercialization closed-loop tests using real Muse production stores."""
from __future__ import annotations

import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from muse.business_opportunities import BusinessOpportunityStore
from muse.omega_api import handle_omega
from muse.lead_intake import (
    BUDGET_CHOICES,
    SERVICE_CHOICES,
    TIMELINE_CHOICES,
    LeadRateLimiter,
    LeadStore,
    export_leads_csv,
)
from muse.revenue_ledger import RevenueLedger, WebhookVerifier
from muse.unit_economics import KILL_METRICS, evaluate_kill_criteria, simulate


class CommercializationLocalClosedLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_opportunity_to_lead_to_ledger_to_unit_economics_closed_loop(self) -> None:
        # 1. Opportunity discovery + evidence + idempotency
        opp_db = self.ws / "data" / "opportunities.sqlite3"
        with BusinessOpportunityStore(opp_db) as store:
            ratings = {
                "demand_signal": 5,
                "willingness_to_pay": 4,
                "delivery_fit": 5,
                "competition_gap": 4,
                "repeatability": 4,
                "risk": 2,
            }
            opp1 = store.create(
                idempotency_key="opp-local-cantonese-pack-001",
                title="粤语短视频本地自动化工作流模板包",
                customer_segment="独立自媒体创作者",
                customer_problem="配音、字幕与剪辑耗时高且云端费用贵",
                proposed_offer="本地离线粤语出片与 QA 工具包",
                validation_test="14 天内发布 3 条本地离线粤语样片并收集线索",
                success_signal="获得 >= 5 条合格创作者线索且单条成本 < $1",
                ratings=ratings,
            )
            opp_dup = store.create(
                idempotency_key="opp-local-cantonese-pack-001",
                title="粤语短视频本地自动化工作流模板包",
                customer_segment="独立自媒体创作者",
                customer_problem="配音、字幕与剪辑耗时高且云端费用贵",
                proposed_offer="本地离线粤语出片与 QA 工具包",
                validation_test="14 天内发布 3 条本地离线粤语样片并收集线索",
                success_signal="获得 >= 5 条合格创作者线索且单条成本 < $1",
                ratings=ratings,
            )
            self.assertEqual(opp1["id"], opp_dup["id"])
            ev = store.add_evidence(
                opp1["id"],
                idempotency_key="ev-001",
                evidence_type="creator_observation",
                epistemic_status="observed",
                summary="实测本地离线工作流单条视频边际云端成本为 0",
            )
            self.assertIsNotNone(ev)
            self.assertEqual(len(store.list_evidence(opportunity_id=opp1["id"])), 1)

        # 2. Lead Intake + Rate Limiter + CSV export + restart persistence
        lead_db = self.ws / "data" / "leads.sqlite3"
        limiter = LeadRateLimiter(max_requests=2, window_seconds=900)
        self.assertTrue(limiter.allow("client-1", now=1000.0))
        self.assertTrue(limiter.allow("client-1", now=1001.0))
        self.assertFalse(limiter.allow("client-1", now=1002.0))

        lead_store = LeadStore(lead_db)
        lead = lead_store.submit({
            "service": sorted(SERVICE_CHOICES)[0],
            "brief": "Interested in local Cantonese workflow pack with offline QA",
            "budget": sorted(BUDGET_CHOICES)[0],
            "timeline": sorted(TIMELINE_CHOICES)[0],
            "contact": "creator@example.test",
            "consent": True,
            "website": "",
            "submission_id": str(uuid.uuid4()),
        })
        self.assertIn("lead_reference", lead)
        # Re-open LeadStore to verify persistence
        lead_store_reopened = LeadStore(lead_db)
        self.assertEqual(lead_store_reopened.count(), 1)
        self.assertIsNotNone(lead_store_reopened.get_lead(lead["lead_reference"]))
        csv_path = export_leads_csv(lead_store_reopened.export_rows(), self.ws / "exports" / "leads.csv")
        self.assertTrue(csv_path.is_file())
        self.assertIn("creator@example.test", csv_path.read_text(encoding="utf-8"))

        # 3. Revenue Ledger + signed webhook ingestion + hash chain + restart integrity
        ledger_db = self.ws / "data" / "commerce" / "revenue-ledger.sqlite3"
        secret = b"local-test-webhook-secret-32bytes!!"
        verifier = WebhookVerifier("local-sim-pay", secret)
        ts = int(time.time())
        body = json.dumps({
            "id": "evt_sim_001",
            "type": "sale.settled",
            "data": {"amount_minor": 4900, "currency": "USD", "product_ref": "cantonese-pack-v1"},
        }).encode("utf-8")
        sig = WebhookVerifier.sign(secret, body, ts)

        with RevenueLedger(ledger_db) as ledger:
            ledger.record_signal("lead", source="local-landing-preview", external_id=lead["lead_reference"])
            ingested = ledger.ingest_webhook(verifier, body, sig)
            self.assertIsNotNone(ingested)
            # Replay same webhook must be idempotent
            replay = ledger.ingest_webhook(verifier, body, sig)
            self.assertIsNotNone(replay)
            self.assertTrue(ledger.verify_chain())

        with RevenueLedger(ledger_db) as ledger2:
            self.assertTrue(ledger2.verify_chain())
            summary = ledger2.summary(currency="USD")
            self.assertEqual(summary.get("settled_revenue_minor"), 4900)

        # 4. Unit Economics simulation + kill-criteria check
        sim = simulate({
            "title": "Local Cantonese Creator Pack",
            "price_hypothesis": "49.00",
            "currency": "USD",
            "payment_fee_rate": "0.029",
            "payment_fee_fixed": "0.30",
            "platform_fee_rate": "0.05",
            "refund_rate": "0.05",
            "compute_cost_per_unit": "1.00",
            "build_hours": "10",
            "hourly_cost": "30.00",
            "fixed_costs": "50.00",
            "scenario_units": [0, 5, 10, 25],
            "counter_evidence": {
                "free_alternatives": "Creators can script FFmpeg and TTS manually for free",
                "switching_friction": "Requires local Windows 11 + Python/FFmpeg setup",
                "distribution_difficulty": "Organic reach may stall without paid ads",
                "compliance_risk": "Platform disclosure rules for AI-assisted narration",
            },
            "kill_criteria": [
                {"metric": sorted(KILL_METRICS)[0], "operator": "<", "threshold": 5, "by_day": 14},
            ],
        })
        self.assertEqual(sim["verdict"], "viable_if_break_even_volume_is_reachable")
        metric_name = sorted(KILL_METRICS)[0]
        kc_pass = evaluate_kill_criteria(sim, {metric_name: 10}, day=14)
        kc_fail = evaluate_kill_criteria(sim, {metric_name: 1}, day=14)
        self.assertEqual(kc_pass["decision"], "continue")
        self.assertEqual(kc_fail["decision"], "kill")
        self.assertTrue(kc_fail["requires_human_confirmation"])

        # 5. Omega API commerce summary & external AI bridge status verification
        code_c, body_c = handle_omega("GET", "/api/v1/omega/commerce/summary", "currency=USD", b"", self.ws)
        self.assertEqual(code_c, 200)
        comm = body_c["commerce"]
        self.assertEqual(comm["opportunity_count"], 1)
        self.assertEqual(comm["consented_leads_count"], 1)
        self.assertEqual(comm["revenue_ledger"]["settled_revenue_minor"], 4900)
        self.assertTrue(comm["revenue_ledger"]["chain_intact"])
        self.assertEqual(comm["revenue_ledger"]["signals_not_revenue"]["lead"], 1)

        code_e, body_e = handle_omega("GET", "/api/v1/omega/external-ai/status", "", b"", self.ws)
        self.assertEqual(code_e, 200)
        ext = body_e["external_ai"]
        self.assertEqual(ext["sole_scheduler"], "MuseCommander")
        self.assertEqual(ext["competing_schedulers"], 0)
        self.assertIn("dsh", ext["loopback_gateways"])
        self.assertIn("super_agent_party", ext["loopback_gateways"])


if __name__ == "__main__":
    unittest.main()
