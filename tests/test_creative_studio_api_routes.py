from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from muse.status_api import create_status_server


class CreativeStudioRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.server, self.token = create_status_server(
            task_db=self.workspace / "data" / "tasks" / "muse.sqlite3",
            progress_db=self.workspace / "data" / "tasks" / "muse.sqlite3",
            capability_db=self.workspace / "data" / "capabilities.sqlite3",
            products_dir=self.workspace / "data" / "products",
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.headers = {"Authorization": f"Bearer {self.token}", "Origin": "tauri://localhost"}

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def _get(self, path: str) -> tuple[int, dict]:
        try:
            with urlopen(Request(self.base + path, headers=self.headers), timeout=5) as response:
                return response.status, json.loads(response.read())
        except HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read())

    def _post(self, path: str, payload: dict) -> tuple[int, dict]:
        body = json.dumps(payload).encode("utf-8")
        headers = {**self.headers, "Content-Type": "application/json"}
        try:
            with urlopen(Request(self.base + path, data=body, headers=headers, method="POST"), timeout=5) as response:
                return response.status, json.loads(response.read())
        except HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read())

    def test_styles_route_returns_four_presets(self) -> None:
        status, data = self._get("/api/v1/studio/styles")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["styles"]), 4)
        self.assertEqual(len(data["narration_styles"]), 4)

    def test_render_route_creates_commander_approval_and_lists_job(self) -> None:
        from tests.test_video_task_worker import strict_test_planner
        from muse.task_queue import TaskQueue

        payload = {
            "topic": "霓虹港风测试", "style": "hk-retro", "narration_style": "yujie_canto",
            "duration_seconds": 30, "aspect_ratio": "9:16",
        }
        with patch("muse.status_api._build_video_commander_planner", return_value=strict_test_planner()):
            status, data = self._post("/api/v1/studio/render", payload)
        self.assertEqual(status, 201)
        job = data["job"]
        self.assertEqual(job["status"], "waiting_approval")
        self.assertEqual(job["stage"], "commander_approval")
        self.assertEqual(job["style"], "hk-retro")
        self.assertEqual(data["plan"]["status"], "planned")
        approval_id = job["result"]["approval_task_id"]
        self.assertRegex(approval_id, r"^[0-9a-f]{32}$")

        status, listing = self._get("/api/v1/studio/render")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["id"] == job["id"] for item in listing["jobs"]))

        status, detail = self._get(f"/api/v1/studio/render/{job['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["job"]["id"], job["id"])
        self.assertEqual(detail["job"]["result"]["approval_task_id"], approval_id)

        status, approvals = self._get("/api/v1/video-approval-requests")
        self.assertEqual(status, 200)
        approval = next(item for item in approvals["approval_requests"] if item["id"] == approval_id)
        self.assertTrue(approval["can_approve"])
        self.assertEqual(approval["attempt_id"], job["result"]["attempt_id"])

        status, approved = self._post(
            f"/api/v1/video-approval-requests/{approval_id}/approve",
            {"confirmation": "APPROVE-VIDEO-ONCE"},
        )
        self.assertEqual(status, 202)
        self.assertTrue(approved["approval_persisted"])
        self.assertTrue(approved["execution_queued"])
        self.assertEqual(approved["gpu_execution"], "not_started")
        with TaskQueue(self.workspace / "data" / "tasks" / "muse.sqlite3") as queue:
            execution = queue.get(approved["execution_ticket_id"])
        self.assertEqual(execution["payload"]["kind"], "video_pipeline")
        self.assertEqual(execution["payload"]["approval_task_id"], approval_id)

        status, approvals = self._get("/api/v1/video-approval-requests")
        self.assertEqual(status, 200)
        approved_row = next(item for item in approvals["approval_requests"] if item["id"] == approval_id)
        self.assertFalse(approved_row["can_approve"])
        self.assertEqual(approved_row["execution_ticket_id"], approved["execution_ticket_id"])
        self.assertEqual(approved_row["execution_status"], "queued")

    def test_render_route_rejects_invalid_request(self) -> None:
        status, data = self._post("/api/v1/studio/render", {"topic": "", "style": "bad"})
        self.assertEqual(status, 400)
        self.assertIn("error", data)
        status, data = self._post("/api/v1/studio/render", {"topic": "合法主题", "duration_seconds": 31})
        self.assertEqual(status, 400)
        self.assertIn("duration_seconds", data["error"])

    def test_generate_script_and_philosophy_inject_routes(self) -> None:
        status, data = self._post("/api/v1/studio/generate-script", {
            "topic": "测试解说", "narration_style": "none",
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "skipped")

        status, data = self._post("/api/v1/studio/philosophy-inject", {"topic": "灵感"})
        self.assertEqual(status, 200)
        self.assertIn(data["status"], {"injected", "blocked"})

    def test_search_media_route_fail_closed_without_engine(self) -> None:
        status, data = self._post("/api/v1/studio/search-media", {"topic": "霓虹", "style": "hk-retro"})
        self.assertEqual(status, 200)
        self.assertIn(data["status"], {"found", "blocked"})


if __name__ == "__main__":
    unittest.main()
