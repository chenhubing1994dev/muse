"""Checkpoint 012 integration tests: Audio precision, Commerce reconciliation & filters, Super Agent controlled dispatch."""
from __future__ import annotations

import inspect
import json
import math
import sqlite3
import struct
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

from muse.commerce_attribution import (
    read_commercial_attribution_summary,
    reconcile_attribution_with_ledger,
    record_commercial_event,
    register_video_commercial_record,
)
from muse.muse_commander import MuseCommander
from muse.omega_api import handle_omega
from muse.one_click_video import discover_media_tools
from muse.revenue_ledger import RevenueLedger, WebhookVerifier
from muse.status_api import create_status_server
from muse.video_audio_mix import evaluate_audio_quality_gate, run_audio_ab_comparison


def _write_wav(path: Path, dur: float = 5.5) -> Path:
    sr = 24000
    n = int(sr * dur)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            env = 0.02 if 2.0 <= t <= 2.2 else (0.55 + 0.3 * math.sin(2 * math.pi * 3.0 * t))
            sig = env * (0.6 * math.sin(2 * math.pi * 200.0 * t) + 0.4 * math.sin(2 * math.pi * 400.0 * t))
            frames += struct.pack("<h", int(max(-1.0, min(1.0, sig)) * 17000))
        wf.writeframes(bytes(frames))
    return path


def _http_json(
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    body: dict | None = None,
) -> tuple[int, dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_audio_qa_distinguishes_lossy_encoding_and_listening_review_pending(tmp_path: Path) -> None:
    inv = discover_media_tools()
    ffmpeg = next(t.executable for t in inv.tools if t.tool_id == "ffmpeg")
    ffprobe = next(t.executable for t in inv.tools if t.tool_id == "ffprobe")

    wav = _write_wav(tmp_path / "source.wav", dur=5.5)
    ab = run_audio_ab_comparison(wav, tmp_path / "ab", ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    qa_b = ab["variant_b_ducked_loudnorm"]
    assert ab["original_wav_preserved"] is True
    assert qa_b["encoding_type"] == "lossy"
    assert qa_b["listening_review_status"] == "LISTENING_REVIEW_PENDING"
    assert qa_b["passed"] is True
    assert qa_b["metrics"]["left_peak_dbfs"] is not None
    assert qa_b["metrics"]["right_peak_dbfs"] is not None
    assert "integrated_lufs_in_range" in qa_b["passed_checks"]
    assert qa_b["failed_checks"] == []

    wav_qa = evaluate_audio_quality_gate(wav, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    assert wav_qa["encoding_type"] == "lossless"
    assert wav_qa["listening_review_status"] == "LISTENING_REVIEW_PENDING"


def test_commerce_reconciliation_idempotency_origin_isolation_and_filters(tmp_path: Path) -> None:
    ws = tmp_path / "comm-recon-ws"
    ws.mkdir(parents=True, exist_ok=True)

    # Register one sandbox record and one test record
    r_sbx = register_video_commercial_record(
        ws, video_plan_id="vid-111111111111", platform="bilibili", cost_minor=1000, data_origin="sandbox"
    )
    r_tst = register_video_commercial_record(
        ws, video_plan_id="vid-222222222222", platform="youtube", cost_minor=500, data_origin="test"
    )

    # Ingest real signed webhook into RevenueLedger
    secret = b"ckpt012-reconcile-secret-32bytes!"
    verifier = WebhookVerifier("local-sim-pay", secret)
    wbody = json.dumps({
        "id": "evt_recon_001",
        "type": "sale.settled",
        "data": {"amount_minor": 4900, "currency": "USD", "product_ref": "pack-v1"},
    }).encode("utf-8")
    wsig = WebhookVerifier.sign(secret, wbody, int(time.time()))
    with RevenueLedger(ws / "data" / "commerce" / "revenue-ledger.sqlite3") as ledger:
        ledger.ingest_webhook(verifier, wbody, wsig)

    # Record settled event twice with same idempotency_key -> deduplicated, never double-counted
    e1 = record_commercial_event(
        ws, record_id=r_sbx["record_id"], revenue_state="settled", amount_minor=4900,
        ledger_entry_id="evt_recon_001", idempotency_key="idem-evt-001",
    )
    e2 = record_commercial_event(
        ws, record_id=r_sbx["record_id"], revenue_state="settled", amount_minor=4900,
        ledger_entry_id="evt_recon_001", idempotency_key="idem-evt-001",
    )
    assert e1.get("deduplicated") is None
    assert e2.get("deduplicated") is True

    # Partial refund
    record_commercial_event(ws, record_id=r_sbx["record_id"], revenue_state="refunded", amount_minor=900)

    # Orphan settled entry on test record (not in RevenueLedger) -> must be flagged by reconciliation!
    record_commercial_event(
        ws, record_id=r_tst["record_id"], revenue_state="settled", amount_minor=2000, ledger_entry_id="evt_ghost_999"
    )

    # Filter by data_origin="sandbox"
    sbx_sum = read_commercial_attribution_summary(ws, data_origin="sandbox")
    assert sbx_sum["attributed_video_count"] == 1
    assert sbx_sum["settled_major"] == 49.0
    assert sbx_sum["refunded_major"] == 9.0
    assert sbx_sum["settled_net_major"] == 40.0
    assert sbx_sum["total_cost_major"] == 10.0
    assert sbx_sum["settled_roi_ratio"] == 3.0
    assert sbx_sum["roi_formula"] == "(settled_net_minor - total_cost_minor) / total_cost_minor"

    # Reconciliation detects the ghost entry while verifying evt_recon_001
    recon = reconcile_attribution_with_ledger(ws, currency="USD")
    assert recon["reconciliation_ok"] is False
    assert "evt_recon_001" in recon["verified_settled_ledger_ids"]
    assert any(d["code"] == "ledger_entry_missing_in_revenue_ledger" and d["ledger_entry_id"] == "evt_ghost_999"
               for d in recon["reconciliation_discrepancies"])

    # Omega API supports query filtering
    code, body = handle_omega("GET", "/api/v1/omega/commerce/summary", "currency=USD&platform=bilibili&data_origin=sandbox", b"", ws)
    assert code == 200
    assert body["commerce"]["video_attribution"]["attributed_video_count"] == 1
    assert "ledger_reconciliation" in body["commerce"]


def test_super_agent_controlled_dispatch_idempotency_approval_and_philosophy_writeback(tmp_path: Path) -> None:
    ws = tmp_path / "sa-dispatch-ws"
    ws.mkdir(parents=True, exist_ok=True)
    token = "sa-dispatch-token-1234567890abcdef"

    sig = inspect.signature(create_status_server)
    cand = {
        "database": ws / "data" / "tasks" / "muse.sqlite3",
        "task_db": ws / "data" / "tasks" / "muse.sqlite3",
        "tasks_db": ws / "data" / "tasks" / "muse.sqlite3",
        "progress_db": ws / "data" / "progress" / "muse.sqlite3",
        "capability_db": ws / "data" / "capabilities" / "muse.sqlite3",
        "bind_host": "127.0.0.1",
        "port": 0,
        "token": token,
        "auth_token": token,
        "workspace_root": ws,
        "products_dir": ws / "data" / "products",
        "products_root": ws / "data" / "products",
    }
    created = create_status_server(**{k: v for k, v in cand.items() if k in sig.parameters})
    srv = created[0] if isinstance(created, tuple) else created
    if isinstance(created, tuple) and len(created) > 1 and isinstance(created[1], str) and created[1]:
        token = created[1]
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        url = f"http://127.0.0.1:{port}/api/v1/commander/super-agent-dispatch"

        # 1. Unauthorized -> 401
        code, _ = _http_json(url, method="POST", body={"task_kind": "research_gap_scan"})
        assert code == 401

        # 2. Invalid confirmation token -> 400
        code, _ = _http_json(url, method="POST", token=token, body={
            "task_kind": "research_gap_scan", "objective": "scan", "requested_by": "user:owner", "confirmation": "BAD"
        })
        assert code == 400

        # 3. Non-human actor -> 403
        code, _ = _http_json(url, method="POST", token=token, body={
            "task_kind": "research_gap_scan", "objective": "scan", "requested_by": "agent:bot", "confirmation": "DISPATCH-SUPER-AGENT-TASK"
        })
        assert code == 403

        # 4. Low-risk read-only task executes via MuseCommander + writes PhilosophyStore + deduplicates on retry
        payload = {
            "task_kind": "commerce_reconcile",
            "objective": "Reconcile commerce attribution against RevenueLedger",
            "requested_by": "user:owner",
            "idempotency_key": "ckpt012-idem-recon-1",
            "confirmation": "DISPATCH-SUPER-AGENT-TASK",
        }
        code, res1 = _http_json(url, method="POST", token=token, body=payload)
        assert code == 200
        d1 = res1["dispatch"]
        assert d1["ok"] is True and d1["deduplicated"] is False and d1["status"] == "succeeded"

        # Retry same idempotency_key -> returns exact same task_id without re-executing!
        code, res2 = _http_json(url, method="POST", token=token, body=payload)
        assert code == 200
        d2 = res2["dispatch"]
        assert d2["deduplicated"] is True and d2["task_id"] == d1["task_id"]

        # Verify persisted in TaskQueue & PhilosophyStore
        with MuseCommander(ws / "data" / "commander") as cmd:
            row = cmd.queue.get(d1["task_id"])
            assert row is not None and row["status"] == "succeeded"
        phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
        assert phil_db.is_file()
        with sqlite3.connect(phil_db) as con:
            cnt = con.execute("SELECT COUNT(*) FROM philosophy_experiences").fetchone()[0]
        assert cnt >= 1

        # 5. High-risk task MUST stop at waiting_approval and NEVER auto-execute!
        code, res_hi = _http_json(url, method="POST", token=token, body={
            "task_kind": "publish_draft_prep",
            "objective": "Prepare manual publish draft",
            "requested_by": "user:owner",
            "idempotency_key": "ckpt012-idem-pub-1",
            "confirmation": "DISPATCH-SUPER-AGENT-TASK",
        })
        assert code == 201
        d_hi = res_hi["dispatch"]
        assert d_hi["status"] == "waiting_approval"
        assert d_hi["approval_status"] == "waiting_approval"
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=5)
