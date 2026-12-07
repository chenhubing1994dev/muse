"""Checkpoint 011 integration tests: Audio QA & A/B, Video Commerce Attribution, and Super Agent Overview API."""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

import pytest

from muse.autoresearch_runner import (
    approve_autoresearch_experiment,
    run_approved_autoresearch_experiment,
    submit_autoresearch_experiment,
)
from muse.commerce_attribution import (
    APPROVE_PUBLISH_DRAFT_TOKEN,
    approve_video_publish_draft,
    read_commercial_attribution_summary,
    record_commercial_event,
    register_video_commercial_record,
)
from muse.lead_intake import BUDGET_CHOICES, SERVICE_CHOICES, TIMELINE_CHOICES, LeadStore
from muse.one_click_video import discover_media_tools
from muse.omega_api import handle_omega
from muse.research_wiki import ResearchWiki
from muse.revenue_ledger import RevenueLedger, WebhookVerifier
from muse.status_api import create_status_server
from muse.video_audio_mix import evaluate_audio_quality_gate, run_audio_ab_comparison


def _write_speech_like_wav(path: Path, duration: float = 3.0) -> Path:
    sr = 24000
    n = int(sr * duration)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            # Modulated speech-like envelope with a brief natural pause
            env = 0.02 if 1.3 <= t <= 1.5 else (0.55 + 0.35 * math.sin(2 * math.pi * 3.5 * t))
            sig = env * (0.6 * math.sin(2 * math.pi * 190.0 * t) + 0.4 * math.sin(2 * math.pi * 380.0 * t))
            frames += struct.pack("<h", int(max(-1.0, min(1.0, sig)) * 18000))
        wf.writeframes(bytes(frames))
    return path


def _http_json(url: str, *, token: str | None = None) -> tuple[int, dict]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_audio_quality_gate_and_nondestructive_ab_comparison(tmp_path: Path) -> None:
    inv = discover_media_tools()
    ffmpeg = next((t.executable for t in inv.tools if t.tool_id == "ffmpeg"), None)
    ffprobe = next((t.executable for t in inv.tools if t.tool_id == "ffprobe"), None)
    assert ffmpeg and ffprobe, "ffmpeg/ffprobe must be available on host"

    wav = _write_speech_like_wav(tmp_path / "cantonese_narration.wav", duration=6.0)
    srt = "1\n00:00:00,100 --> 00:00:02,800\n第一句粵語旁白\n\n2\n00:00:03,100 --> 00:00:05,800\n第二句粵語旁白\n"
    ab = run_audio_ab_comparison(wav, tmp_path / "ab_out", ffmpeg_path=ffmpeg, ffprobe_path=ffprobe, srt_text=srt)

    assert ab["original_wav_preserved"] is True
    qa_b = ab["variant_b_ducked_loudnorm"]
    assert qa_b["passed"] is True, f"Variant B failed audio QA: {qa_b}"
    m = qa_b["metrics"]
    assert -24.0 <= m["integrated_lufs"] <= -14.0
    assert m["true_peak_dbfs"] <= -1.0
    assert m["clipping_detected"] is False
    assert m["channels"] == 2
    assert qa_b["checks"]["stereo_balance_ok"] is True

    # Direct gate check also works standalone
    direct = evaluate_audio_quality_gate(
        tmp_path / "ab_out" / "mix_variant_b_ducked_loudnorm.m4a",
        ffmpeg_path=ffmpeg,
        ffprobe_path=ffprobe,
        voice_wav_path=wav,
    )
    assert direct["passed"] is True
    assert direct["metrics"]["voice_reference_lufs"] is not None


def test_video_commercial_attribution_revenue_states_and_publish_gate(tmp_path: Path) -> None:
    ws = tmp_path / "commerce-ws"
    ws.mkdir(parents=True, exist_ok=True)

    # 1. Register video as draft_only (can_publish=False)
    rec = register_video_commercial_record(
        ws,
        video_plan_id="vid-a488b993ce4a",
        video_version=1,
        platform="bilibili",
        landing_page_slug="cantonese-video-factory",
        campaign_id="cmp-ckpt011",
        cost_minor=1000,
        currency="USD",
    )
    rid = rec["record_id"]
    assert rec["publish_status"] == "draft_only"
    assert rec["can_publish"] is False

    # 2. Publish draft approval rejects agent & wrong confirmation token
    with pytest.raises(PermissionError):
        approve_video_publish_draft(ws, record_id=rid, approved_by="agent:bot", confirmation=APPROVE_PUBLISH_DRAFT_TOKEN)
    with pytest.raises(ValueError):
        approve_video_publish_draft(ws, record_id=rid, approved_by="user:owner", confirmation="WRONG")

    approved = approve_video_publish_draft(
        ws, record_id=rid, approved_by="user:owner", confirmation=APPROVE_PUBLISH_DRAFT_TOKEN
    )
    assert approved["publish_status"] == "approved_for_manual_publish"
    assert approved["can_publish"] is False

    # 3. Settled revenue without verified RevenueLedger entry_id must fail closed
    with pytest.raises(ValueError, match="RevenueLedger"):
        record_commercial_event(ws, record_id=rid, revenue_state="settled", amount_minor=4900)

    # 4. Real LeadStore + RevenueLedger signed webhook ingestion
    lead = LeadStore(ws / "data" / "leads.sqlite3").submit({
        "service": sorted(SERVICE_CHOICES)[0],
        "brief": "Cantonese video factory commercial pack",
        "budget": sorted(BUDGET_CHOICES)[0],
        "timeline": sorted(TIMELINE_CHOICES)[0],
        "contact": "buyer@example.test",
        "consent": True,
        "website": "",
        "submission_id": str(uuid.uuid4()),
    })
    secret = b"ckpt011-webhook-secret-32-bytes!!"
    verifier = WebhookVerifier("local-sim-pay", secret)
    body = json.dumps({
        "id": "evt_ckpt011_001",
        "type": "sale.settled",
        "data": {"amount_minor": 4900, "currency": "USD", "product_ref": "cantonese-pack-v1"},
    }).encode("utf-8")
    sig = WebhookVerifier.sign(secret, body, int(time.time()))
    with RevenueLedger(ws / "data" / "commerce" / "revenue-ledger.sqlite3") as ledger:
        ingested = ledger.ingest_webhook(verifier, body, sig)
        assert ingested is not None

    record_commercial_event(ws, record_id=rid, lead_id=lead["lead_reference"], conversion_event="lead_submitted")
    record_commercial_event(ws, record_id=rid, revenue_state="estimated", amount_minor=9900)
    record_commercial_event(ws, record_id=rid, revenue_state="unverified", amount_minor=2500)
    record_commercial_event(
        ws, record_id=rid, revenue_state="settled", amount_minor=4900, ledger_entry_id="evt_ckpt011_001"
    )
    record_commercial_event(ws, record_id=rid, revenue_state="refunded", amount_minor=900)

    summary = read_commercial_attribution_summary(ws)
    assert summary["attributed_video_count"] == 1
    assert summary["approved_for_manual_publish_count"] == 1
    assert summary["attributed_leads_count"] == 1
    assert summary["revenue_by_state_minor"]["estimated"] == 9900
    assert summary["revenue_by_state_minor"]["unverified"] == 2500
    assert summary["revenue_by_state_minor"]["settled"] == 4900
    assert summary["revenue_by_state_minor"]["refunded"] == 900
    assert summary["settled_net_minor"] == 4000
    assert summary["settled_roi_ratio"] == 3.0  # (4000 - 1000) / 1000

    # 5. Exposed via Omega commerce summary API
    code, payload = handle_omega("GET", "/api/v1/omega/commerce/summary", "currency=USD", b"", ws)
    assert code == 200
    assert payload["commerce"]["video_attribution"]["settled_net_minor"] == 4000


def test_super_agent_overview_live_http_aggregates_real_stores(tmp_path: Path) -> None:
    ws = tmp_path / "super-agent-ws"
    ws.mkdir(parents=True, exist_ok=True)
    token = "super-agent-overview-token-1234567890abcdef"

    # Populate ResearchWiki with supporting + refuting evidence
    with ResearchWiki(ws / "data" / "research" / "knowledge.sqlite3") as wiki:
        claim = wiki.add_claim("Subtitle-timed BGM ducking improves Cantonese voice intelligibility")
        s1 = wiki.add_source("https://audio-lab.org/ducking", title="Audio Lab")
        s2 = wiki.add_source("https://counter-study.net/ducking-limits", title="Counter Study")
        t1 = "Measured +4.2 dB speech-to-BGM ratio improvement with subtitle ducking."
        t2 = "Over-aggressive ducking release causes pumping artifacts."
        s1 = wiki.mark_source_read(s1, excerpt=t1, content_sha256=hashlib.sha256(t1.encode()).hexdigest())
        s2 = wiki.mark_source_read(s2, excerpt=t2, content_sha256=hashlib.sha256(t2.encode()).hexdigest())
        wiki.add_evidence(claim, s1, stance="supports", excerpt=t1)
        wiki.add_evidence(claim, s2, stance="refutes", excerpt=t2)

    # Populate Autoresearch + PhilosophyStore
    sub = submit_autoresearch_experiment(
        ws,
        title="Audio ducking release tune",
        hypothesis="420ms release reduces pumping",
        baseline_script='import json\nprint(json.dumps({"pumping_score": 10.0}))\n',
        candidate_script='import json\nprint(json.dumps({"pumping_score": 4.0}))\n',
        objective_metric="pumping_score",
        direction="minimize",
        minimum_improvement=2.0,
    )
    approve_autoresearch_experiment(ws, sub["experiment_id"], approved_by="user:owner")
    run_approved_autoresearch_experiment(ws, sub["experiment_id"])

    # Populate commerce attribution
    register_video_commercial_record(ws, video_plan_id="vid-112233445566", platform="bilibili")

    # Start live Sidecar HTTP server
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
    server = created[0] if isinstance(created, tuple) else created
    if isinstance(created, tuple) and len(created) > 1 and isinstance(created[1], str) and created[1]:
        token = created[1]
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        url = f"http://127.0.0.1:{port}/api/v1/commander/super-agent-overview"
        code, _ = _http_json(url)
        assert code == 401

        code, body = _http_json(url, token=token)
        assert code == 200
        ov = body["overview"]
        assert ov["sole_scheduler"] == "MuseCommander"
        assert ov["research_wiki"]["claims_count"] == 1
        assert ov["research_wiki"]["contested_claims_count"] == 1
        assert ov["autoresearch"]["total_experiments"] == 1
        assert ov["autoresearch"]["kept_count"] == 1
        assert ov["philosophy_store"]["experiences_count"] >= 1
        assert ov["commerce"]["attributed_video_count"] == 1
        assert str(ws) not in json.dumps(ov)
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=5)
