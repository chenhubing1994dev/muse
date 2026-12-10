"""Loopback HTTP integration tests for `/api/v1/genesis/*` routes in `status_api`."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from muse.dual_track_memory import DualTrackMemory
from muse.status_api import create_status_server
from muse.task_queue import TaskQueue


def _request(url: str, *, method: str = "GET", token: str | None = None, payload: dict | None = None) -> tuple[int, dict]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_genesis_control_center_http_routes_enforce_auth_and_human_gate(tmp_path: Path) -> None:
    tasks_db = tmp_path / "tasks.sqlite3"
    progress_db = tmp_path / "progress.sqlite3"
    cap_db = tmp_path / "capabilities.sqlite3"

    with TaskQueue(tasks_db) as q:
        task = q.enqueue(
            "Genesis X route test",
            {"kind": "code_change", "diff_sha256": "a" * 64},
            require_approval=True,
        )
        task_id = task["id"]

    with DualTrackMemory(tmp_path / "dual_track_memory.sqlite3") as dtm:
        dtm.record_agent_experience("HTTP route test agent note", source="genesis_test")
        dtm.remember_user_statement("Secret user note must stay hidden", source="user_chat")

    server, token = create_status_server(
        task_db=tasks_db,
        progress_db=progress_db,
        capability_db=cap_db,
        port=0,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        # 1. Unauthenticated request is rejected with 401
        code, _ = _request(f"{base}/api/v1/genesis/control-center")
        assert code == 401

        # 2. Authenticated GET returns full 8-view snapshot with clean agent memory & no user leak
        code, body = _request(f"{base}/api/v1/genesis/control-center", token=token)
        assert code == 200
        assert body["control"]["status"] == "active"
        assert body["overview"]["pending_approval_count"] == 1
        assert body["overview"]["agent_memory_clean"] is True
        assert body["approval_center"]["self_approval_allowed"] is False
        assert "Secret user note" not in json.dumps(body)

        # 3. Non-human actor cannot pause or approve
        code, _ = _request(
            f"{base}/api/v1/genesis/control",
            method="POST",
            token=token,
            payload={"action": "pause", "actor": "agent:evolution_loop"},
        )
        assert code == 403

        code, _ = _request(
            f"{base}/api/v1/genesis/approve",
            method="POST",
            token=token,
            payload={"task_id": task_id, "issuer": "agent:evolution_loop", "confirmation": "APPROVE"},
        )
        assert code == 403

        # 4. Human pause persists across GET, then human resume restores active
        code, paused = _request(
            f"{base}/api/v1/genesis/control",
            method="POST",
            token=token,
            payload={"action": "pause", "actor": "user:owner", "reason": "reviewing"},
        )
        assert code == 200
        assert paused["control"]["status"] == "paused"

        code, snap_paused = _request(f"{base}/api/v1/genesis/control-center", token=token)
        assert code == 200
        assert snap_paused["control"]["status"] == "paused"

        code, resumed = _request(
            f"{base}/api/v1/genesis/control",
            method="POST",
            token=token,
            payload={"action": "resume", "actor": "user:owner"},
        )
        assert code == 200
        assert resumed["control"]["status"] == "active"

        # 5. Explicit human approval issues signed credential
        code, approved = _request(
            f"{base}/api/v1/genesis/approve",
            method="POST",
            token=token,
            payload={"task_id": task_id, "issuer": "user:owner", "confirmation": "APPROVE"},
        )
        assert code == 200
        assert approved["credential_issued"] is True
        assert approved["approval_token"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
