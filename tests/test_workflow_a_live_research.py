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
    enqueue_next_round_research_from_gaps,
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

    def test_detect_knowledge_gaps_and_enqueue_next_round_tickets(self) -> None:
        from muse.commander_api import handle_commander
        from muse.research_wiki import ResearchWiki

        wiki_db = self.ws / "data" / "research" / "knowledge.sqlite3"
        with ResearchWiki(wiki_db) as wiki:
            c_insuff = wiki.add_claim("未充分核验的本地缓存假设")
            c_supported_no_counter = wiki.add_claim("只有正证缺少反证搜索的主张")
            s1 = wiki.mark_source_read(
                wiki.add_source("https://indep-one.org/a", title="One"),
                excerpt="Supports claim strongly.",
                content_sha256=_sha("one"),
            )
            s2 = wiki.mark_source_read(
                wiki.add_source("https://indep-two.net/b", title="Two"),
                excerpt="Independent confirmation.",
                content_sha256=_sha("two"),
            )
            wiki.add_evidence(c_supported_no_counter, s1, stance="supports", excerpt="Supports claim strongly.")
            wiki.add_evidence(c_supported_no_counter, s2, stance="supports", excerpt="Independent confirmation.")
            wiki.add_source("https://unread.example.com/pending", title="Pending URL")
            wiki.add_failure(c_insuff, "超时重试风暴", lesson="缺少退避上限导致级联失败")

        code, g_body = handle_commander("GET", "/api/v1/commander/research-gaps", b"", self.ws)
        self.assertEqual(code, 200)
        counts = g_body["gaps"]["counts"]
        self.assertGreaterEqual(counts["insufficient_evidence_claims"], 1)
        self.assertGreaterEqual(counts["missing_counter_search_claims"], 1)
        self.assertGreaterEqual(counts["unread_sources"], 1)
        self.assertGreaterEqual(counts["unaddressed_failures"], 1)
        self.assertGreaterEqual(counts["prioritized_next_topics"], 3)

        code, eq_body = handle_commander(
            "POST",
            "/api/v1/commander/research-gaps/enqueue",
            json.dumps({"max_tasks": 3, "confirmation": "ENQUEUE-NEXT-RESEARCH"}).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 201)
        tickets = eq_body["next_round"]["enqueued_tickets"]
        self.assertEqual(len(tickets), 3)
        self.assertTrue(all(t["status"] == "waiting_approval" for t in tickets))
        self.assertIsNotNone(eq_body["next_round"]["philosophy_experience_id"])

        # Idempotent replay does not duplicate tickets
        repeat = enqueue_next_round_research_from_gaps(self.ws, max_tasks=3)
        self.assertEqual([t["task_id"] for t in repeat["enqueued_tickets"]], [t["task_id"] for t in tickets])

    def test_refresh_claim_citations_detects_stale_source_in_knowledge_gaps(self) -> None:
        from muse.research_wiki import ResearchWiki

        wiki_db = self.ws / "data" / "research" / "knowledge.sqlite3"
        url = "https://journal.example.org/paper-v1"
        orig_text = "Empirical section: local deterministic verification eliminates silent drift."
        excerpt = "eliminates silent drift"
        start = orig_text.index(excerpt)
        with ResearchWiki(wiki_db) as wiki:
            claim = wiki.add_claim("确定性校验消除静默漂移")
            src = wiki.add_source(url, title="Journal Paper")
            ev = wiki.knowledge.record_claim_evidence(
                claim["id"], src["id"], direction="support_search_candidate"
            )
            anchor = {
                "verified": True,
                "source_url": url,
                "source_sha256": _sha(orig_text),
                "excerpt": excerpt,
                "start_char": start,
                "end_char": start + len(excerpt),
                "excerpt_sha256": _sha(excerpt),
                "fetched_at": "2026-12-01T00:00:00+00:00",
                "content_type": "text/plain",
            }
            wiki.knowledge.record_claim_evidence_review(
                ev["id"],
                reviewer_id="independent-reviewer",
                verdict="supports",
                rationale="Direct verbatim anchor",
                citation_anchor=anchor,
            )

            class ChangedReader:
                def read(self, target_url: str, *, max_bytes: int, max_chars: int) -> dict[str, Any]:
                    drifted = "Updated paper: the earlier passage was retracted."
                    return {
                        "url": target_url,
                        "text": drifted,
                        "sha256": _sha(drifted),
                        "truncated": False,
                        "status_code": 200,
                        "fetched_at": "2026-12-06T12:00:00+00:00",
                    }

            counts = wiki.refresh_claim_citations(claim["id"], reader=ChangedReader())
            self.assertEqual(counts["checked"], 1)
            self.assertEqual(counts["stale"], 1)

            gaps = wiki.detect_knowledge_gaps()
            self.assertEqual(gaps["counts"]["stale_citations"], 1)
            self.assertEqual(gaps["stale_citations"][0]["outcome"], "content_changed")
            self.assertEqual(gaps["prioritized_next_topics"][0]["gap_kind"], "stale_citation_reverification")
            self.assertEqual(gaps["prioritized_next_topics"][0]["priority"], 85)


if __name__ == "__main__":
    unittest.main()
