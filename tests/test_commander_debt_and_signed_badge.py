"""Tests for Checkpoint 012:
1. Entrypoint registry debt reduction (DEBT_CEILING lowered to 8; galaxy/route-preview,
   metaphysics/yijing, and feedback execute inside Muse Commander tickets with receipts;
   direct core bypass is refused and hash-chained to bypass_audit.jsonl).
2. Pending Ed25519 signed-review visibility in GET /api/v1/commander/status across
   both Commander and Runtime TaskQueue stores without leaking host paths.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse import entrypoint_registry as reg
from muse.commander_gate import BypassCommanderError
from muse.commander_routes import (
    preview_galaxy_route_core,
    record_structured_feedback_core,
    run_yijing_inquiry_core,
)
from muse.status_api import create_status_server
from muse.task_queue import TaskQueue
from muse.worker import run_once


def _http_json(url: str, *, method: str = "GET", token: str | None = None, body: dict | None = None) -> tuple[int, dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {"Origin": "tauri://localhost"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_debt_ceiling_lowered_and_cores_refuse_bypass(tmp_path: Path) -> None:
    assert reg.DEBT_CEILING <= 4
    debt_entries = [k for k, (cls, _) in reg.all_entries().items() if cls == "debt"]
    assert len(debt_entries) <= reg.DEBT_CEILING

    ws = tmp_path / "bypass-ws"
    ws.mkdir(parents=True, exist_ok=True)
    with pytest.raises(BypassCommanderError):
        record_structured_feedback_core(
            ws, ws / "imp.sqlite3", category="usability", tag="workflow_gap", severity=3, commander_ctx={}
        )
    with pytest.raises(BypassCommanderError):
        preview_galaxy_route_core(ws, goal="架构审查", task_db=None, agent_db=None, commander_ctx=None)
    with pytest.raises(BypassCommanderError):
        run_yijing_inquiry_core(ws, {"mode": "trigram_pair", "lower_bits": "111", "upper_bits": "000"}, commander_ctx={})

    audit_file = ws / "data" / "commander" / "bypass_audit.jsonl"
    assert audit_file.is_file()
    lines = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 3


def test_migrated_routes_produce_commander_receipts_and_status_lists_pending_signed_reviews(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "ckpt012-ws"
    (ws / "data" / "tasks").mkdir(parents=True, exist_ok=True)
    (ws / "data" / "progress").mkdir(parents=True, exist_ok=True)
    (ws / "data" / "capabilities").mkdir(parents=True, exist_ok=True)
    (ws / "data" / "improvements").mkdir(parents=True, exist_ok=True)
    (ws / "data" / "commander").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    rt_db = ws / "data" / "tasks" / "muse.sqlite3"
    with TaskQueue(rt_db) as q:
        tid = q.enqueue(
            "Self-evolution patch candidate",
            {"kind": "signed_build", "topic": "governed-patch", "_test_evidence": "Ran 4 tests\nOK\n"},
        )["id"]

    parked = run_once(
        rt_db,
        {"signed_build": lambda payload: {"patched": payload["topic"]}},
        approval_required_kinds=frozenset(),
        signed_review_required_kinds=frozenset({"signed_build"}),
        task_id=tid,
    )
    assert parked is not None and parked["status"] == "waiting_approval"

    server, token = create_status_server(
        task_db=rt_db,
        progress_db=ws / "data" / "progress" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities" / "muse.sqlite3",
        improvement_db=ws / "data" / "improvements" / "muse.sqlite3",
        port=0,
    )
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"

        # 1. Commander status surfaces the parked Ed25519 signed-review ticket cleanly
        code, st = _http_json(f"{base_url}/api/v1/commander/status", token=token)
        assert code == 200
        pending = st["status"]["pending_signed_reviews"]
        assert pending["count"] == 1
        assert pending["review_desk_href"] == "/review-desk.html"
        assert pending["items"][0]["task_id"] == tid
        assert pending["items"][0]["store"] == "runtime"
        assert str(ws) not in json.dumps(st, ensure_ascii=False)

        # 2. Migrated POST routes run inside MuseCommander tickets with cryptographic receipts
        code_fb, fb = _http_json(
            f"{base_url}/api/v1/feedback",
            method="POST",
            token=token,
            body={"category": "usability", "tag": "workflow_gap", "severity": 3},
        )
        assert code_fb == 201
        assert fb["commander"]["status"] == "succeeded"
        assert len(fb["commander"]["receipt_sha256"]) == 64

        code_rp, rp = _http_json(
            f"{base_url}/api/v1/galaxy/route-preview",
            method="POST",
            token=token,
            body={"goal": "研究并审查视频沙箱架构"},
        )
        assert code_rp == 200
        assert rp["readonly_preview"] is True
        assert rp["dispatched"] is False
        assert rp["commander"]["status"] == "succeeded"

        code_yj, yj = _http_json(
            f"{base_url}/api/v1/metaphysics/yijing",
            method="POST",
            token=token,
            body={"mode": "trigram_pair", "lower_bits": "111", "upper_bits": "000"},
        )
        assert code_yj == 200
        assert yj["epistemic_status"] == "symbolic_hypothesis_only"
        assert yj["is_evidence"] is False
        assert yj["commander"]["status"] == "succeeded"

        # 3. Park a second signed-review ticket in the Commander TaskQueue DB and verify
        #    Review Desk initialize + list + detail + Ed25519 sign-approve end-to-end!
        monkeypatch.setenv("MUSE_REVIEWER_VAULT_DIR", str(tmp_path / "isolated-reviewer-vault"))
        cmd_db = ws / "data" / "commander" / "tasks.sqlite3"
        with TaskQueue(cmd_db) as cq:
            cmd_tid = cq.enqueue(
                "Commander-store signed review item",
                {"kind": "signed_build", "topic": "commander-side", "_test_evidence": "Ran 2 tests\nOK\n"},
            )["id"]
        cmd_parked = run_once(
            cmd_db,
            {"signed_build": lambda payload: {"patched": payload["topic"]}},
            approval_required_kinds=frozenset(),
            signed_review_required_kinds=frozenset({"signed_build"}),
            task_id=cmd_tid,
        )
        assert cmd_parked is not None and cmd_parked["status"] == "waiting_approval"

        code_init, init_body = _http_json(
            f"{base_url}/api/v1/reviewer-key/initialize",
            method="POST",
            token=token,
            body={
                "passphrase": "test-reviewer-passphrase-1234",
                "confirm_passphrase": "test-reviewer-passphrase-1234",
                "confirmation": "INIT-REVIEWER-KEY",
            },
        )
        assert code_init == 201
        assert init_body["key"]["initialized"] is True

        code_sr, sr_list = _http_json(f"{base_url}/api/v1/signed-reviews", token=token)
        assert code_sr == 200
        listed_ids = {item["task_id"] for item in sr_list["reviews"]}
        assert {tid, cmd_tid} <= listed_ids

        code_det, sr_det = _http_json(f"{base_url}/api/v1/signed-reviews/{cmd_tid}", token=token)
        assert code_det == 200
        assert sr_det["review"]["hashes_match"] is True

        code_dec, sr_dec = _http_json(
            f"{base_url}/api/v1/signed-reviews/{cmd_tid}/decide",
            method="POST",
            token=token,
            body={
                "verdict": "approve",
                "passphrase": "test-reviewer-passphrase-1234",
                "note": "verified commander-side review",
                "confirmation": "SIGN-REVIEW",
            },
        )
        assert code_dec == 200
        assert sr_dec["result"]["status"] == "succeeded"
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=3)
