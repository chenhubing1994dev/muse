"""Tests for Workflow A live public research grounding and Wiki-to-Script brief (P1-2)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from muse.workflow_a import (
    approve_and_finish,
    build_verified_script_brief_from_wiki,
    run_workflow_a,
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class WorkflowALiveResearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_offline_workflow_a_stays_insufficient_evidence(self) -> None:
        res = run_workflow_a(self.ws, "本地自主研究如何避免回声室", live_research=False)
        self.assertEqual(res["statuses"]["inspire"], "succeeded")
        self.assertEqual(res["statuses"]["research"], "succeeded")
        self.assertEqual(res["statuses"]["evolve"], "waiting_approval")
        r_state = json.loads((Path(res["run_dir"]) / "research.json").read_text(encoding="utf-8"))
        self.assertFalse(r_state["live_research"])
        self.assertTrue(all(v == "insufficient_evidence" for v in r_state["verdicts"].values()))

    def test_live_research_requires_approval_deduplicates_domains_and_generates_honest_brief(self) -> None:
        def stub_fetcher(query: str) -> dict[str, list[dict[str, Any]]]:
            return {
                "supports": [
                    {
                        "url": "https://alpha.example.org/study-1",
                        "title": "Alpha Independent Study",
                        "excerpt": "Empirical study supporting structured verification.",
                        "content_sha256": _sha("alpha-body-1"),
                    },
                    {
                        # Same registrable domain must collapse into 1 independent voice
                        "url": "https://sub.alpha.example.org/reprint",
                        "title": "Alpha Subdomain Reprint",
                        "excerpt": "Duplicate domain copy.",
                        "content_sha256": _sha("alpha-body-2"),
                    },
                    {
                        "url": "https://beta.example.net/replication",
                        "title": "Beta Replication",
                        "excerpt": "Independent replication confirms findings.",
                        "content_sha256": _sha("beta-body-1"),
                    },
                ],
                "refutes": [
                    {
                        "url": "https://counter.example.edu/critique",
                        "title": "Counter Critique",
                        "excerpt": "Points out latency overhead and edge-case failure modes.",
                        "content_sha256": _sha("counter-body-1"),
                    }
                ],
            }

        res = run_workflow_a(
            self.ws,
            "独立正反证检索是否提升假设准确度",
            live_research=True,
            research_fetcher=stub_fetcher,
        )
        # Live research must pause at waiting_approval before hitting external sources
        self.assertEqual(res["statuses"]["inspire"], "succeeded")
        self.assertEqual(res["statuses"]["research"], "waiting_approval")

        finished = approve_and_finish(
            self.ws,
            res,
            approved_by="user:research-owner",
            live_research=True,
            research_fetcher=stub_fetcher,
        )
        self.assertEqual(finished["statuses"]["research"], "succeeded")
        self.assertTrue(finished["receipts"]["ok"])

        r_state = json.loads((Path(res["run_dir"]) / "research.json").read_text(encoding="utf-8"))
        self.assertTrue(r_state["live_research"])
        # Because both independent supports AND counter-evidence exist, verdict must be contested (honest)
        for cid, counts in r_state["evidence_counts"].items():
            self.assertEqual(counts["supports"], 2)  # 3 URLs across 2 registrable domains
            self.assertEqual(counts["refutes"], 1)
            self.assertEqual(r_state["verdicts"][cid], "contested")

        # Wiki-to-script brief preserves epistemic prefix honestly
        brief = build_verified_script_brief_from_wiki(
            self.ws / "data" / "research" / "knowledge.sqlite3",
            list(r_state["verdicts"].keys()),
        )
        self.assertGreaterEqual(len(brief), 1)
        self.assertEqual(brief[0]["verdict"], "contested")
        self.assertIn("存在反证／争议", brief[0]["title"])


if __name__ == "__main__":
    unittest.main()
