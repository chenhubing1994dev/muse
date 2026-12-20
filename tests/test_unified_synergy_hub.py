"""Focused integration tests for Muse Unified Synergy Hub across all five pillars."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from muse.dual_track_memory import DualTrackMemory
from muse.money_center_api import handle_money_center
from muse.unified_synergy_hub import classify_synergy_intent


class UnifiedSynergyHubTest(unittest.TestCase):
    def test_intent_classification_routes_modes_cleanly(self) -> None:
        self.assertEqual(classify_synergy_intent("", "smart_auto")["resolved_mode"], "full_loop")
        self.assertEqual(
            classify_synergy_intent("帮我做一条高留存短视频脚本与剪辑", "smart_auto")["resolved_mode"],
            "video_only",
        )
        self.assertEqual(
            classify_synergy_intent("只做研究：分析本地多智能体协作瓶颈", "smart_auto")["resolved_mode"],
            "research_only",
        )
        self.assertEqual(
            classify_synergy_intent("任意课题", "wealth_pack")["resolved_mode"],
            "full_loop",
        )

    def test_end_to_end_omniflow_preserves_dual_track_and_connects_stores(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            mem_db = ws / "data" / "memory" / "muse.sqlite3"
            mem_db.parent.mkdir(parents=True, exist_ok=True)
            with DualTrackMemory(mem_db) as dtm:
                dtm.remember_user_statement(
                    "我关注高复利的数字工具产品与自动化内容生产。",
                    source="test_user_seed",
                    tag="fact",
                    kind="preference",
                )

            payload = json.dumps({
                "goal": "独立开发者效率工具包与增长漏斗",
                "mode": "full_loop",
                "render_video": False,
            }).encode("utf-8")
            status_code, resp = handle_money_center(
                "POST", "/api/v1/money-center/synergy/run", "", payload, ws
            )
            self.assertEqual(status_code, 200, resp)
            self.assertTrue(resp["ok"])
            self.assertTrue(resp["ticket_id"])

            receipt = resp["result"]
            spark = receipt["stages"]["spark"]
            self.assertGreaterEqual(spark["user_context_recalled"], 1)
            self.assertIs(spark["symbolic_spark"]["is_evidence"], False)
            self.assertIs(spark["symbolic_spark"]["is_prediction"], False)
            self.assertIn("symbolic_inspiration", spark["symbolic_spark"]["epistemic_labels"])

            # Verify zero User-Track contamination (User Track still has exact 1 entry; Agent Track gained 1)
            with DualTrackMemory(mem_db) as dtm:
                self.assertEqual(len(dtm.store.list_memories(track="user", limit=20)), 1)
                self.assertGreaterEqual(len(dtm.store.list_memories(track="agent", limit=20)), 1)
                audit = dtm.contamination_audit()
                self.assertEqual(audit.get("contaminated_count", 0), 0)

            code_snap, snap_resp = handle_money_center(
                "GET", "/api/v1/money-center/synergy/snapshot", "", b"", ws
            )
            self.assertEqual(code_snap, 200)
            pillars = {p["id"]: p for p in snap_resp["synergy"]["pillars"]}
            self.assertGreaterEqual(pillars["spark"]["primary_count"], 2)
            self.assertGreaterEqual(pillars["cognition"]["primary_count"], 5)
            self.assertGreaterEqual(pillars["wealth"]["primary_count"], 1)
            self.assertGreaterEqual(pillars["evolution"]["primary_count"], 2)

            # Verify Eight-Meridian + Immortal Cultivation fusion & 4-in-1 high-utility workbench
            cult = receipt["stages"]["cultivation"]
            self.assertGreaterEqual(cult["score_gained"], 75)
            self.assertTrue(cult["realm_breakthrough"])
            self.assertEqual(cult["spirit_companion"]["name"], "玄金灵狐")

            hub = snap_resp["synergy"]["eight_meridians_hub"]
            self.assertEqual(hub["lit_meridians_count"], 8)
            self.assertEqual(hub["meridian_resonance_pct"], 100)

            fid = receipt["stages"]["wealth"]["factory_id"]
            wb_html = (
                ws
                / "data"
                / "commerce"
                / "wealth_factory"
                / fid
                / "03_sellable_product"
                / "app"
                / "productivity_workbench.html"
            ).read_text(encoding="utf-8")
            for tab_id in ("tab-diag", "tab-calc", "tab-sop", "tab-brief"):
                self.assertIn(tab_id, wb_html)

            code_evo, evo_resp = handle_money_center(
                "POST",
                "/api/v1/money-center/meridians/evolve",
                "",
                json.dumps({"seed_focus": "高便利度效率微工具"}).encode("utf-8"),
                ws,
            )
            self.assertEqual(code_evo, 200)
            self.assertEqual(len(evo_resp["result"]["creative_blueprints"]), 3)

            # Verify zero-idea opportunity board & polymorphic forge
            code_board, board_resp = handle_money_center(
                "GET",
                "/api/v1/money-center/opportunity-board",
                "category=all",
                b"",
                ws,
            )
            self.assertEqual(code_board, 200)
            self.assertEqual(len(board_resp["board"]["archetypes"]), 6)
            self.assertGreaterEqual(len(board_resp["board"]["opportunities"]), 3)

            code_zero, zero_resp = handle_money_center(
                "POST",
                "/api/v1/money-center/synergy/run",
                "",
                json.dumps({"goal": "", "mode": "full_loop", "render_video": False}).encode("utf-8"),
                ws,
            )
            self.assertEqual(code_zero, 200)
            z_wealth = zero_resp["result"]["stages"]["wealth"]
            self.assertTrue(z_wealth["executed"])
            self.assertIn("product_archetype", z_wealth)
            self.assertEqual(len(z_wealth["monetization_playbook"]["channels"]), 5)

            # Verify quick real-sale bookkeeping + cultivation XP bridge
            code_sale, sale_resp = handle_money_center(
                "POST",
                "/api/v1/money-center/quick-sale",
                "",
                json.dumps({
                    "product_title": zero_resp["result"]["goal"],
                    "channel": "xiaohongshu",
                    "currency": "USD",
                    "amount": 39.0,
                }).encode("utf-8"),
                ws,
            )
            self.assertEqual(code_sale, 200)
            self.assertGreater(sale_resp["result"]["cultivation_xp_awarded"], 0)

            # Verify HTTP server sends Access-Control-Allow-Origin on /api/v1/artifacts/* & wealth-factory/asset
            import threading
            from urllib.request import Request, urlopen
            from muse.status_api import create_status_server

            srv, tok = create_status_server(
                task_db=ws / "data/tasks/muse.sqlite3",
                progress_db=ws / "data/progress/muse.sqlite3",
                capability_db=ws / "data/capabilities/muse.sqlite3",
                agent_db=ws / "data/agents/muse.sqlite3",
                improvement_db=ws / "data/improvements/muse.sqlite3",
                knowledge_db=ws / "data/research/knowledge.sqlite3",
                report_dir=ws / "data/research/reports",
                products_dir=ws / "data/products",
                port=0,
            )
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                rep_dl = receipt["stages"]["cognition"]["artifact_download_path"]
                req_rep = Request(
                    base + rep_dl,
                    headers={"Authorization": f"Bearer {tok}", "Origin": "tauri://localhost"},
                )
                with urlopen(req_rep, timeout=5) as r_rep:
                    self.assertEqual(r_rep.status, 200)
                    self.assertEqual(r_rep.headers.get("Access-Control-Allow-Origin"), "tauri://localhost")

                req_asset = Request(
                    base + z_wealth["primary_app_url"],
                    headers={"Authorization": f"Bearer {tok}", "Origin": "tauri://localhost"},
                )
                with urlopen(req_asset, timeout=5) as r_asset:
                    self.assertEqual(r_asset.status, 200)
                    self.assertEqual(r_asset.headers.get("Access-Control-Allow-Origin"), "tauri://localhost")
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
